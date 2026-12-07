
"""Database-backed graph-based music discovery service.

Connects the MusicVault database to the inherited graph traversal
and recommendation ranking algorithms.
"""

from __future__ import annotations

import uuid

from collections import Counter
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.services.deck_ranking import (
    CatalogArtist,
    CatalogTrack,
    DeckItem,
    rank_deck,
)

from app.services.graph_walk import (
    ALGORITHM_VERSION,
    Edge,
    UserSeeds,
    build_graph,
)

from app.services.similarity import TrackFeatures

from db.queries.discovery import (
    DiscoveryInputs,
    get_discovery_inputs,
)

from models.artist import Artist
from models.song import Song


# =========================================================
# 1. Discovery Result Container
# =========================================================

@dataclass(frozen=True)
class DiscoveryResult:
    """Personalized discovery results and associated metadata."""

    algorithm_version: str
    items: list[DeckItem]
    songs: dict[str, Song]
    artists: dict[str, Artist]


# =========================================================
# 2. Track Feature Construction
# =========================================================

def build_track_features(song: Song) -> TrackFeatures:
    """Convert a database song into similarity-scoring features."""

    artist_ids = frozenset(
        str(credit.artist_id)
        for credit in song.artist_credits
    )

    genres = frozenset(
        genre.lower()
        for credit in song.artist_credits
        for genre in (credit.artist.genres or [])
    )

    return TrackFeatures(
        track_id=str(song.id),
        artists=artist_ids,
        genres=genres,
        audio=dict(song.audio_features or {}),
    )


# =========================================================
# 3. Artist Graph Construction
# =========================================================

def build_edges(inputs: DiscoveryInputs) -> list[Edge]:
    """Convert stored artist relationships into graph edges."""

    return [
        Edge(
            str(edge.src_artist_id),
            str(edge.dst_artist_id),
            edge.provider,
            edge.weight,
        )
        for edge in inputs.edges
    ]


def build_catalog_artists(
    inputs: DiscoveryInputs,
) -> list[CatalogArtist]:
    """Construct artist metadata used by the deck ranker."""

    top_tags = {}

    # Tags are already ordered by weight in the query layer.
    # Keep the highest-ranked tag for each artist.
    for tag in inputs.tags:
        top_tags.setdefault(
            str(tag.artist_id),
            tag.tag,
        )

    return [
        CatalogArtist(
            artist_id=str(artist.id),
            fans=artist.fans,
            top_tag=top_tags.get(str(artist.id)),
        )
        for artist in inputs.artists
    ]


# =========================================================
# 4. Candidate Track Construction
# =========================================================

def build_catalog_tracks(
    songs: list[Song],
) -> list[CatalogTrack]:
    """Convert database songs into graph ranking candidates."""

    tracks = []

    for song in songs:

        # Songs without artist credits cannot participate
        # in graph-based discovery.
        if not song.artist_credits:
            continue

        primary_artist = min(
            song.artist_credits,
            key=lambda credit: credit.position,
        )

        tracks.append(
            CatalogTrack(
                artist_id=str(primary_artist.artist_id),
                features=build_track_features(song),
            )
        )

    return tracks


# =========================================================
# 5. Personalized User Seeds
# =========================================================

def build_user_seeds(
    inputs: DiscoveryInputs,
) -> UserSeeds:
    """Construct personalized graph inputs from stored user data."""

    saved_artists = set()
    liked_artists = set()
    disliked_artists = Counter()
    top_track_artists = []

    excluded_song_ids = {
        preference.song_id
        for preference in inputs.preferences
        if preference.preference_type in ("disliked", "skipped")
    }

    # Translate song preferences into artist preferences.
    for preference in inputs.preferences:

        artist_ids = {
            str(credit.artist_id)
            for credit in preference.song.artist_credits
        }

        if preference.preference_type == "saved":
            saved_artists.update(artist_ids)

        elif preference.preference_type == "liked":
            liked_artists.update(artist_ids)

        elif preference.preference_type == "disliked":
            disliked_artists.update(artist_ids)

    # Preserve the ranking of the user's listening history.
    for entry in inputs.top_songs:

        if entry.song_id in excluded_song_ids:
            continue

        if not entry.song.artist_credits:
            continue

        primary_artist = min(
            entry.song.artist_credits,
            key=lambda credit: credit.position,
        )

        top_track_artists.append(
            str(primary_artist.artist_id)
        )

    return UserSeeds(
        saved_artists=frozenset(saved_artists),
        top_track_artists=tuple(top_track_artists),
        liked_artists=frozenset(liked_artists),
        dislikes=dict(disliked_artists),
    )


# =========================================================
# 6. Excluded Songs
# =========================================================

def build_exclusions(
    inputs: DiscoveryInputs,
) -> set[str]:
    """Identify songs that must not appear in recommendations."""

    excluded = {
        str(preference.song_id)
        for preference in inputs.preferences
        if preference.preference_type in ("disliked", "skipped")
    }

    # Avoid recommending songs already used as taste seeds.
    excluded.update(
        str(song.id)
        for song in inputs.recommendations.seeds
    )

    return excluded


# =========================================================
# 7. Discovery Engine
# =========================================================

def generate_discovery(
    db: Session,
    user_id: uuid.UUID,
    limit: int = 20,
    time_range: str = "medium_term",
) -> DiscoveryResult:
    """Generate personalized graph-based song recommendations."""

    if limit < 1 or limit > 100:
        raise ValueError("limit must be between 1 and 100")

    # Retrieve database-backed algorithm inputs.
    inputs = get_discovery_inputs(
        db,
        user_id,
        time_range,
    )

    # Construct the artist graph.
    edges = build_edges(inputs)
    graph = build_graph(edges)

    # Construct personalized user interests.
    seeds = build_user_seeds(inputs)

    # Construct catalog artist metadata.
    catalog_artists = build_catalog_artists(inputs)

    # Construct candidate tracks.
    catalog_tracks = build_catalog_tracks(
        inputs.recommendations.candidates
    )

    # Construct audio and genre preference inputs.
    seed_features = [
        build_track_features(song)
        for song in inputs.recommendations.seeds
    ]

    exclusions = build_exclusions(inputs)

    # Execute the inherited graph-based ranking algorithm.
    items = rank_deck(
        graph=graph,
        seeds=seeds,
        seed_features=seed_features,
        artists=catalog_artists,
        tracks=catalog_tracks,
        limit=limit,
        exclude=exclusions,
    )

    # Preserve metadata for API response construction.
    songs = {
        str(song.id): song
        for song in inputs.recommendations.candidates
    }

    artists = {
        str(artist.id): artist
        for artist in inputs.artists
    }

    return DiscoveryResult(
        algorithm_version=ALGORITHM_VERSION,
        items=items,
        songs=songs,
        artists=artists,
    )
