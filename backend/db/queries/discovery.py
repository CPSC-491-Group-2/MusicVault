
"""Database queries for graph-based music discovery."""

from __future__ import annotations

import uuid

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from db.queries.recommendations import (
    RecommendationInputs,
    get_recommendation_inputs,
)
from db.queries.top_songs import get_top_songs

from models.artist import Artist, ArtistEdge, ArtistTag, SongArtist
from models.song import Song
from models.user_preference import UserPreference
from models.user_top_song import UserTopSong


# =========================================================
# 1. Discovery Input Container
# =========================================================

@dataclass(frozen=True)
class DiscoveryInputs:
    """Database records required by the graph discovery engine."""

    artists: list[Artist]
    edges: list[ArtistEdge]
    tags: list[ArtistTag]
    preferences: list[UserPreference]
    top_songs: list[UserTopSong]
    recommendations: RecommendationInputs


# =========================================================
# 2. Catalog Queries
# =========================================================

def get_discovery_artists(db: Session) -> list[Artist]:
    """Retrieve artists and their catalog metadata."""

    return list(
        db.scalars(
            select(Artist).order_by(Artist.id)
        ).all()
    )


def get_discovery_edges(db: Session) -> list[ArtistEdge]:
    """Retrieve the directed artist similarity relationships."""

    return list(
        db.scalars(
            select(ArtistEdge).order_by(
                ArtistEdge.src_artist_id,
                ArtistEdge.dst_artist_id,
                ArtistEdge.provider,
            )
        ).all()
    )


def get_discovery_tags(db: Session) -> list[ArtistTag]:
    """Retrieve artist tags for recommendation variety rules."""

    return list(
        db.scalars(
            select(ArtistTag).order_by(
                ArtistTag.artist_id,
                ArtistTag.weight.desc().nulls_last(),
                ArtistTag.provider,
                ArtistTag.tag,
            )
        ).all()
    )


# =========================================================
# 3. User-Specific Queries
# =========================================================

def get_discovery_preferences(
    db: Session,
    user_id: uuid.UUID,
) -> list[UserPreference]:
    """Retrieve preferences and their associated songs and artists."""

    return list(
        db.scalars(
            select(UserPreference)
            .where(UserPreference.user_id == user_id)
            .options(
                selectinload(UserPreference.song)
                .selectinload(Song.artist_credits)
                .selectinload(SongArtist.artist)
            )
            .order_by(
                UserPreference.created_at,
                UserPreference.id,
            )
        ).all()
    )


# =========================================================
# 4. Combined Discovery Inputs
# =========================================================

def get_discovery_inputs(
    db: Session,
    user_id: uuid.UUID,
    time_range: str = "medium_term",
) -> DiscoveryInputs:
    """Load the catalog and personalized inputs for one user."""

    recommendations = get_recommendation_inputs(
        db,
        user_id,
        time_range,
    )

    return DiscoveryInputs(
        artists=get_discovery_artists(db),
        edges=get_discovery_edges(db),
        tags=get_discovery_tags(db),
        preferences=get_discovery_preferences(db, user_id),
        top_songs=get_top_songs(db, user_id, time_range),
        recommendations=recommendations,
    )
