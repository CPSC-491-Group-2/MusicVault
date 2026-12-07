
"""Verify the database-backed Discovery Engine service."""

from __future__ import annotations

import argparse

from sqlalchemy import select

from seed_discovery_data import SessionLocal

from app.services.discovery import generate_discovery
from app.services.deck_ranking import check_variety
from app.services.discovery import build_catalog_artists

from db.queries.discovery import get_discovery_inputs

from models.user import User


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Test database-backed discovery recommendations."
    )

    parser.add_argument(
        "--email",
        required=True,
        help="Email address of the demonstration account.",
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Maximum number of recommendations.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_arguments()

    with SessionLocal() as db:

        user = db.execute(
            select(User).where(User.email == args.email)
        ).scalar_one_or_none()

        if user is None:
            raise RuntimeError(
                "Demonstration user not found."
            )

        result = generate_discovery(
            db,
            user.id,
            limit=args.limit,
        )

        print()
        print("=" * 60)
        print("DATABASE-BACKED DISCOVERY ENGINE")
        print("=" * 60)

        print(f"Algorithm: {result.algorithm_version}")
        print(f"Requested recommendations: {args.limit}")
        print(f"Recommendations returned: {len(result.items)}")

        print()
        print("Personalized recommendations:")
        print()

        for position, item in enumerate(
            result.items,
            start=1,
        ):

            song = result.songs[item.track_id]
            artist = result.artists[item.artist_id]

            reason = " -> ".join(
                result.artists[artist_id].name
                for artist_id in item.reason_path
            )

            print(f"{position}. {song.title}")
            print(f"   Artist: {artist.name}")
            print(f"   Score: {item.score:.6f}")
            print(f"   Graph: {item.components['graph']:.6f}")
            print(
                f"   Similarity: "
                f"{item.components['similarity']:.6f}"
            )
            print(
                f"   Discovery: "
                f"{item.components['discovery']:.6f}"
            )
            print(f"   Reason: {reason or 'Cold start'}")
            print()

        # Verify the inherited variety constraints.
        inputs = get_discovery_inputs(db, user.id)

        catalog = {
            artist.artist_id: artist
            for artist in build_catalog_artists(inputs)
        }

        violations = check_variety(
            result.items,
            catalog,
        )

        print("=" * 60)

        if violations:
            print("Variety check: FAILED")

            for violation in violations:
                print(f"  {violation}")
        else:
            print("Variety check: PASS")

        track_ids = [
            item.track_id
            for item in result.items
        ]

        if len(track_ids) == len(set(track_ids)):
            print("Duplicate recommendation check: PASS")
        else:
            print("Duplicate recommendation check: FAILED")

        print("=" * 60)


if __name__ == "__main__":
    main()
