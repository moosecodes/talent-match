"""
Centralized configuration management for TikTok Live Analysis Project.
Handles environment variables with validation and fallbacks.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class Config:
    """Configuration management with environment variable validation."""

    def __init__(self):
        self.project_root = self._find_project_root()
        self.validate_environment()

    def _find_project_root(self) -> Path:
        """Find project root directory."""
        try:
            # Start from current file's directory
            current = Path(__file__).resolve().parent
        except NameError:
            current = Path.cwd()

        # Look for project markers, going up the directory tree
        for _ in range(5):  # Check up to 5 levels up
            if any(
                (current / marker).exists() for marker in ['requirements.txt', '.git', 'recon.py', 'pyproject.toml']):
                return current
            if current == current.parent:  # Reached filesystem root
                break
            current = current.parent

        # Fallback to current working directory
        return Path.cwd()

    def validate_environment(self):
        """Validate critical environment variables."""
        missing_vars = []

        # Check for recon.py requirements
        if not os.getenv("TIKTOK_LIVE_USERNAMES_URL"):
            missing_vars.append("TIKTOK_LIVE_USERNAMES_URL")

        if missing_vars:
            print(f"Warning: Missing environment variables: {', '.join(missing_vars)}")
            print("Create a .env file based on .env.example for full functionality")

    # Recon Configuration
    @property
    def csv_url(self) -> str:
        """CSV file path/URL for TikTok usernames."""
        url = os.getenv("JOB_LISTINGS_URL", "")
        if not url:
            raise ValueError("JOB_LISTINGS_URL environment variable is required")
        return url

    @property
    def recon_interval(self) -> int:
        """Scan interval in seconds."""
        try:
            return int(os.getenv("RECON_INTERVAL_SECONDS", "300"))
        except ValueError:
            return 300

    # Dashboard Configuration
    @property
    def dashboard_port(self) -> int:
        """Default dashboard port."""
        try:
            return int(os.getenv("DEFAULT_DASHBOARD_PORT", "5112"))
        except ValueError:
            return 5112

    # Sound Configuration
    @property
    def enable_sound(self) -> bool:
        """Whether to enable sound notifications."""
        return os.getenv("ENABLE_SOUND", "true").lower() in ("true", "1", "yes", "on")

    @property
    def recon_alert_sound(self) -> Path:
        """Path to recon alert sound file."""
        custom_path = os.getenv("RECON_ALERT_SOUND")
        if custom_path and Path(custom_path).exists():
            return Path(custom_path)
        return self.project_root / "sounds" / "happy_pop.mp3"

    @property
    def record_alert_sound(self) -> Path:
        """Path to record alert sound file."""
        custom_path = os.getenv("RECORD_ALERT_SOUND")
        if custom_path and Path(custom_path).exists():
            return Path(custom_path)
        return self.project_root / "sounds" / "keyboard.mp3"

    # Logging Configuration
    @property
    def log_level(self) -> str:
        """Logging level."""
        level = os.getenv("LOG_LEVEL", "INFO").upper()
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        return level if level in valid_levels else "INFO"

    # Directory paths
    @property
    def templates_dir(self) -> Path:
        """Templates directory path."""
        templates_path = self.project_root / "templates"
        # Create directory if it doesn't exist
        templates_path.mkdir(exist_ok=True)
        return templates_path

    @property
    def sounds_dir(self) -> Path:
        """Sounds directory path."""
        sounds_path = self.project_root / "sounds"
        # Create directory if it doesn't exist
        sounds_path.mkdir(exist_ok=True)
        return sounds_path

    @property
    def intel_dir(self) -> Path:
        """Intelligence/data output directory."""
        intel_path = self.project_root / "intel"
        # Create directory if it doesn't exist
        intel_path.mkdir(exist_ok=True)
        return intel_path

# Global config instance
config = Config()
