import re


class LocationParser:
    @staticmethod
    def extract_country(location: str | None) -> str:
        if not location:
            return ""

        parts = [part.strip() for part in location.split(",") if part.strip()]
        if not parts:
            return ""

        return parts[-1].lower()

    @staticmethod
    def extract_parts(location: str | None) -> set[str]:
        """Split "Remote - Germany", "Germany (Remote)" and similar into parts."""
        if not location:
            return set()

        parts = re.split(r"[,;/|()]|\s[-–—]\s", location)
        return {part.strip().lower() for part in parts if part.strip()}
