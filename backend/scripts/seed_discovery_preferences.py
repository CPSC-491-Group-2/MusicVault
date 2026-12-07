
"""Seed demonstration user preferences for the Discovery Engine.

This script translates inherited synthetic user profiles into
database-backed song preferences and ranked listening history.

Supported profiles:
    - indie
    - mixed
    - empty

For local development and demonstration purposes only.
"""

from __future__ import annotations

import argparse
import uuid

from sqlalchemy import select

# Reuse the catalog seed script's environment configuration,
# sample loader, and deterministic UUID generation.
from seed_discovery_data import (
    SessionLocal,
    load_sample,
    sample_uuid,
)

from models.song import Song
from models.user import User
from models.user_preference import UserPreference
from models.user_top_song import UserTopSong


TIME_RANGE = "medium_term"


# =========================================================
# 1. Command-Line Arguments
# =========================================================

def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Seed a local MusicVault demo user's preferences."
    )

    parser.add_argument(
        "--email",
        required=True,
        help="Email address of the existing demonstration user.",
    )

    parser.add_argument(
        "--profile",
        choices=["indie", "mixed", "empty"],
        default="indie",
        help="Synthetic music preference profile.",
    )

    return parser.parse_args()


# =========================================================
# 2. Utility Functions
# =========================================================

def find_user(db, email: str) -> User:
    """Retrieve an existing user by email."""

    user = db.execute(
        select(User).where(User.email == email)
    ).scalar_one_or_none()

    if user is None:
        raise RuntimeError(
            "User not found. Register a demonstration account first."
        )

    return user


def build_track_lookup(sample: dict) -> dict:
    """Group synthetic tracks by their credited artist."""

    lookup = {}

    for track in sample["tracks"]:
        artist_id = track["artist_id"]

        lookup.setdefault(artist_id, []).append(track["id"])

    for tracks in lookup.values():
        tracks.sort()

    return lookup


def get_artist_track(
    lookup: dict,
    artist_id: str,
    index: int = 0,
) -> str:
    """Retrieve a deterministic representative track for an artist."""

    tracks = lookup.get(artist_id, [])

    if index >= len(tracks):
        raise RuntimeError(
            f"Insufficient sample tracks for artist {artist_id}."
        )

    return tracks[index]


def preference_uuid(
    user_id: uuid.UUID,
    song_id: uuid.UUID,
) -> uuid.UUID:
    """Generate a deterministic demo preference identifier."""

    return sample_uuid(
        f"preference:{user_id}:{song_id}"
    )


def top_song_uuid(
    user_id: uuid.UUID,
    song_id: uuid.UUID,
) -> uuid.UUID:
    """Generate a deterministic demo listening history identifier."""

    return sample_uuid(
        f"top-song:{user_id}:{song_id}:{TIME_RANGE}"
    )


# =========================================================
# 3. Translate Sample Profile
# =========================================================

def build_preferences(profile: dict, lookup: dict) -> dict:
    """Translate artist-level preferences into song preferences."""

    preferences = {}

    def add_preference(track_id: str, preference_type: str):
        previous = preferences.get(track_id)

        if previous is not None and previous != preference_type:
            raise RuntimeError(
                f"Conflicting preferences for track {track_id}."
            )

        preferences[track_id] = preference_type

    # Saved artists.
    for artist_id in profile["saved_artists"]:
        track_id = get_artist_track(lookup, artist_id)
        add_preference(track_id, "saved")

    # Liked artists.
    for artist_id in profile["liked_artists"]:
        track_id = get_artist_track(lookup, artist_id)
        add_preference(track_id, "liked")

    # Disliked artists.
    # Use distinct songs to represent multiple dislikes.
    for artist_id, count in profile["dislikes"].items():
        for index in range(count):
            track_id = get_artist_track(
                lookup,
                artist_id,
                index,
            )

            add_preference(track_id, "disliked")

    # Explicitly excluded tracks.
    for track_id in profile["exclude"]:
        add_preference(track_id, "skipped")

    return preferences


def build_top_songs(profile: dict, lookup: dict) -> list:
    """Translate top artists into ranked listening history."""

    top_songs = []

    for rank, artist_id in enumerate(
        profile["top_track_artists"],
        start=1,
    ):
        track_id = get_artist_track(lookup, artist_id)

        top_songs.append(
            {
                "track_id": track_id,
                "rank": rank,
            }
        )

    return top_songs


# =========================================================
# 4. Validate Existing Catalog
# =========================================================

def validate_catalog(db, sample: dict) -> None:
    """Ensure the synthetic music catalog has already been seeded."""

    expected_ids = {
        sample_uuid(track["id"])
        for track in sample["tracks"]
    }

    stored_ids = set(
        db.execute(
            select(Song.id).where(
                Song.id.in_(expected_ids)
            )
        ).scalars().all()
    )

    missing_ids = expected_ids - stored_ids

    if missing_ids:
        raise RuntimeError(
            "Discovery catalog is incomplete. "
            "Run seed_discovery_data.py first."
        )


# =========================================================
# 5. Seed User Preferences
# =========================================================

def seed_preferences(
    db,
    user_id: uuid.UUID,
    preferences: dict,
) -> int:
    """Insert demonstration song preferences safely."""

    count = 0

    for track_id, preference_type in preferences.items():
        song_id = sample_uuid(track_id)

        record_id = preference_uuid(
            user_id,
            song_id,
        )

        existing = db.execute(
            select(UserPreference).where(
                UserPreference.user_id == user_id,
                UserPreference.song_id == song_id,
            )
        ).scalar_one_or_none()

        # Do not overwrite independently created preferences.
        if existing is not None:
            if existing.id != record_id:
                raise RuntimeError(
                    f"Existing non-demo preference for {track_id}. "
                    "Use a dedicated demonstration account."
                )

        db.merge(
            UserPreference(
                id=record_id,
                user_id=user_id,
                song_id=song_id,
                preference_type=preference_type,
                rating=None,
            )
        )

        count += 1

    db.flush()

    return count


# =========================================================
# 6. Seed Ranked Listening History
# =========================================================

def seed_top_songs(
    db,
    user_id: uuid.UUID,
    top_songs: list,
) -> int:
    """Insert ranked demonstration listening history."""

    count = 0

    for entry in top_songs:
        song_id = sample_uuid(entry["track_id"])
        rank = entry["rank"]

        record_id = top_song_uuid(
            user_id,
            song_id,
        )

        existing = db.execute(
            select(UserTopSong).where(
                UserTopSong.user_id == user_id,
                UserTopSong.time_range == TIME_RANGE,
                UserTopSong.rank == rank,
            )
        ).scalar_one_or_none()

        # Protect independently collected listening history.
        if existing is not None:
            if existing.id != record_id:
                raise RuntimeError(
                    f"Existing listening history at rank {rank}. "
                    "Use a dedicated demonstration account."
                )

        db.merge(
            UserTopSong(
                id=record_id,
                user_id=user_id,
                song_id=song_id,
                time_range=TIME_RANGE,
                rank=rank,
            )
        )

        count += 1

    db.flush()

    return count


# =========================================================
# 7. Validate Target Account
# =========================================================

def validate_demo_account(
    db,
    user_id: uuid.UUID,
    preferences: dict,
    top_songs: list,
) -> None:
    """Reject unrelated data or a conflicting previously seeded profile."""

    expected_preferences = {
        preference_uuid(user_id, sample_uuid(track_id))
        for track_id in preferences
    }

    expected_top_songs = {
        top_song_uuid(
            user_id,
            sample_uuid(entry["track_id"]),
        ): entry["rank"]
        for entry in top_songs
    }

    existing_preferences = db.execute(
        select(UserPreference).where(
            UserPreference.user_id == user_id
        )
    ).scalars().all()

    existing_top_songs = db.execute(
        select(UserTopSong).where(
            UserTopSong.user_id == user_id
        )
    ).scalars().all()

    for row in existing_preferences:
        if row.id not in expected_preferences:
            raise RuntimeError(
                "Account contains unrelated preferences or "
                "a different demo profile. Use a fresh demo account."
            )

    for row in existing_top_songs:
        if (
            row.id not in expected_top_songs
            or row.rank != expected_top_songs[row.id]
        ):
            raise RuntimeError(
                "Account contains unrelated listening history or "
                "a different demo profile. Use a fresh demo account."
            )


# =========================================================
# 8. Main Execution
# =========================================================

def main() -> None:
    args = parse_arguments()

    sample = load_sample()

    profile = sample["profiles"][args.profile]

    lookup = build_track_lookup(sample)

    preferences = build_preferences(profile, lookup)

    top_songs = build_top_songs(profile, lookup)

    with SessionLocal() as db:

        # Restrict execution to the local development database.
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
            print("Validating discovery catalog...")
            validate_catalog(db, sample)

            print("Locating demonstration user...")
            user = find_user(db, args.email)

            print("Validating demonstration account...")
            validate_demo_account(
                db,
                user.id,
                preferences,
                top_songs,
            )

            print("Seeding user preferences...")
            preference_count = seed_preferences(
                db,
                user.id,
                preferences,
            )

            print("Seeding ranked listening history...")
            top_song_count = seed_top_songs(
                db,
                user.id,
                top_songs,
            )

            db.commit()

        except Exception:
            db.rollback()
            print("Preference seeding failed. Changes rolled back.")
            raise

    print()
    print("=" * 50)
    print("Discovery user preferences seeded successfully.")
    print("=" * 50)

    print(f"Profile: {args.profile}")
    print(f"Saved artists: {len(profile['saved_artists'])}")
    print(f"Liked artists: {len(profile['liked_artists'])}")
    print(f"Dislikes: {sum(profile['dislikes'].values())}")
    print(f"Excluded tracks: {len(profile['exclude'])}")
    print(f"Preferences processed: {preference_count}")
    print(f"Top songs processed: {top_song_count}")
    print(f"Listening history range: {TIME_RANGE}")

    print("=" * 50)


if __name__ == "__main__":
    main()
