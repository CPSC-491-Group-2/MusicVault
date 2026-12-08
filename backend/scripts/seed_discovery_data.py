
"""Seed the local MusicVault discovery catalog using inherited sample data.

This script populates:
    - artists
    - artist_tags
    - artist_edges
    - songs
    - song_artists

The dataset is synthetic and intended for local development
and demonstration purposes only.
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv


# =========================================================
# 1. Project Configuration
# =========================================================

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent

sys.path.insert(0, str(BACKEND_DIR))

# Load environment variables before importing the database.
load_dotenv(PROJECT_ROOT / ".env")

from db.session import SessionLocal
from models.artist import Artist, ArtistEdge, ArtistTag, SongArtist
from models.song import Song

import models


SAMPLE_FILE = (
    BACKEND_DIR / "scripts" / "data" / "graph_walk_sample.json"
)

SEED_SOURCE = "discovery_demo"


# =========================================================
# 2. Utility Functions
# =========================================================

def sample_uuid(sample_id: str) -> uuid.UUID:
    """Generate a consistent UUID for a synthetic sample record.

    Deterministic UUIDs allow the script to be executed
    repeatedly without creating duplicate catalog records.
    """
    return uuid.uuid5(
        uuid.NAMESPACE_URL,
        f"musicvault:discovery-demo:{sample_id}",
    )


def load_sample() -> dict:
    """Load the inherited Discovery Engine sample dataset."""
    with SAMPLE_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def deduplicate_edges(edges: list[dict]) -> list[dict]:
    """Remove duplicate artist relationships.

    The artist_edges table uses a composite primary key:
        src_artist_id
        dst_artist_id
        provider

    Following the existing build_graph() implementation,
    retain the highest score for each duplicate relationship.
    """
    unique_edges = {}

    for edge in edges:
        key = (
            edge["source"],
            edge["target"],
            edge["provider"],
        )

        previous = unique_edges.get(key)

        if previous is None or edge["score"] > previous["score"]:
            unique_edges[key] = edge

    return list(unique_edges.values())


# =========================================================
# 3. Catalog Seeding
# =========================================================

def seed_catalog(db, sample: dict) -> dict:
    """Populate the database with the sample discovery catalog."""

    artist_lookup = {
        artist["id"]: artist
        for artist in sample["artists"]
    }

    unique_edges = deduplicate_edges(sample["edges"])

    # -----------------------------------------------------
    # 3.1 Insert artists
    # -----------------------------------------------------

    print("Seeding artists...")

    for artist in sample["artists"]:
        db.merge(
            Artist(
                id=sample_uuid(artist["id"]),
                name=artist["name"],
                fans=artist.get("fans"),
                fans_source=SEED_SOURCE,
                genres=[artist["cluster"]],
                genres_source=SEED_SOURCE,
            )
        )

    db.flush()

    # -----------------------------------------------------
    # 3.2 Insert artist tags
    # -----------------------------------------------------

    print("Seeding artist tags...")

    tag_count = 0

    for artist in sample["artists"]:
        tag = artist.get("top_tag")

        if tag:
            db.merge(
                ArtistTag(
                    artist_id=sample_uuid(artist["id"]),
                    tag=tag,
                    provider=SEED_SOURCE,
                    weight=1.0,
                )
            )

            tag_count += 1

    db.flush()

    # -----------------------------------------------------
    # 3.3 Insert unique artist relationships
    # -----------------------------------------------------

    print("Seeding artist relationships...")

    print(f"Original edges: {len(sample['edges'])}")
    print(f"Unique edges: {len(unique_edges)}")
    print(
        f"Duplicate edges removed: "
        f"{len(sample['edges']) - len(unique_edges)}"
    )

    for edge in unique_edges:
        db.merge(
            ArtistEdge(
                src_artist_id=sample_uuid(edge["source"]),
                dst_artist_id=sample_uuid(edge["target"]),
                provider=edge["provider"],
                weight=edge["score"],
            )
        )

    db.flush()

    # -----------------------------------------------------
    # 3.4 Insert synthetic songs
    # -----------------------------------------------------

    print("Seeding songs...")

    for track in sample["tracks"]:
        artist = artist_lookup[track["artist_id"]]

        db.merge(
            Song(
                id=sample_uuid(track["id"]),
                title=f"Demo Track {track['id']}",
                artist_name=artist["name"],
                audio_features=track.get("audio"),
                audio_features_source=SEED_SOURCE,
            )
        )

    db.flush()

    # -----------------------------------------------------
    # 3.5 Associate songs with artists
    # -----------------------------------------------------

    print("Seeding song-to-artist relationships...")

    for track in sample["tracks"]:
        db.merge(
            SongArtist(
                song_id=sample_uuid(track["id"]),
                artist_id=sample_uuid(track["artist_id"]),
                position=1,
            )
        )

    db.flush()

    return {
        "artists": len(sample["artists"]),
        "tags": tag_count,
        "original_edges": len(sample["edges"]),
        "unique_edges": len(unique_edges),
        "duplicates_removed": (
            len(sample["edges"]) - len(unique_edges)
        ),
        "songs": len(sample["tracks"]),
        "song_artists": len(sample["tracks"]),
    }


# =========================================================
# 4. Main Execution
# =========================================================

def main() -> None:
    sample = load_sample()

    with SessionLocal() as db:

        # Prevent accidentally seeding a remote or
        # production database.
        url = db.get_bind().url

        if (
            url.host not in ("localhost", "127.0.0.1")
            or url.database != "musicvault"
        ):
            raise RuntimeError(
                "Seeding is restricted to the local "
                "musicvault database."
            )

        try:
            results = seed_catalog(db, sample)

            # Commit only after every insertion succeeds.
            db.commit()

        except Exception:
            # Roll back all uncommitted catalog changes.
            db.rollback()
            print("Catalog seeding failed. Changes rolled back.")
            raise

    print()
    print("=" * 50)
    print("Discovery catalog seeded successfully.")
    print("=" * 50)

    print(f"Artists processed: {results['artists']}")
    print(f"Artist tags processed: {results['tags']}")
    print(f"Original edges: {results['original_edges']}")
    print(f"Unique edges processed: {results['unique_edges']}")
    print(f"Duplicate edges removed: {results['duplicates_removed']}")
    print(f"Songs processed: {results['songs']}")
    print(f"Song-artist associations: {results['song_artists']}")

    print("=" * 50)


if __name__ == "__main__":
    main()
