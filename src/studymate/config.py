"""Read optional settings from a local JSON file."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import NoReturn

from .storage import save_json
from .validators import validate_days

CONFIG_PATH = Path('config.json')
DEFAULT_DATA_PATH = Path('data/records.json')
DEFAULT_AGENDA_DAYS = 7


@dataclass(frozen=True)
class Settings:
    data_path: Path = DEFAULT_DATA_PATH
    agenda_days: int = DEFAULT_AGENDA_DAYS
    default_revision_days: int = 7
    default_lead_days: int = 3
    next_limit: int = 5
    show_chart: bool = False
    show_stats: bool = False


def check_separate_path(path: Path, config_path: Path) -> None:
    """Reject paths that would overwrite the settings file, including aliases."""
    if path.resolve() == config_path.resolve() or (
            path.exists() and config_path.exists() and path.samefile(config_path)):
        raise ValueError(f'File must be different from {config_path}')


def validate_data_path(value: str, config_path: Path) -> Path:
    """Check that the store can occupy a file path separate from settings."""
    if not isinstance(value, str) or not value.strip() or '\x00' in value or value.strip().endswith('/'):
        raise ValueError('data_path must be a nonempty file path')
    path = Path(value.strip())
    check_separate_path(path, config_path)
    if path.is_dir() or any(parent.is_file() for parent in path.parents):
        raise ValueError('data_path must point to a file under a directory')
    return path


def save_settings(path: Path, settings: Settings) -> None:
    """Validate the data path and write the settings as JSON."""
    values = asdict(settings)
    values['data_path'] = str(validate_data_path(str(settings.data_path), path))
    save_json(path, values)


def _reject_json_constant(value: str) -> NoReturn:
    """Reject nonstandard JSON numbers such as NaN."""
    raise ValueError(f'{value} is not valid JSON')


def load_settings(path: Path) -> Settings:
    """Load settings, keeping relative data paths relative to the working directory."""
    try:
        raw = path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return Settings()
    except UnicodeError as exc:
        raise ValueError(f'{path}: settings are not valid UTF-8') from exc

    try:
        values = json.loads(raw, parse_constant=_reject_json_constant)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f'{path}: invalid JSON: {exc}') from exc
    if not isinstance(values, dict):
        raise ValueError(f'{path}: JSON settings must be an object')

    defaults = Settings()

    def number(key: str, minimum: int = 1) -> int:
        """Read a bounded integer setting or its default."""
        value = values.get(key, getattr(defaults, key))
        if type(value) is not int:
            raise ValueError(f'{key} must be an integer from {minimum} to 365')
        return validate_days(value, key, minimum)

    def toggle(key: str) -> bool:
        """Read a boolean setting without coercing strings or numbers."""
        value = values.get(key, getattr(defaults, key))
        if not isinstance(value, bool):
            raise ValueError(f'{key} must be true or false')
        return value

    try:
        return Settings(
            data_path=validate_data_path(values.get('data_path', str(defaults.data_path)), path),
            agenda_days=number('agenda_days'),
            default_revision_days=number('default_revision_days'),
            default_lead_days=number('default_lead_days', 0),
            next_limit=number('next_limit'),
            show_chart=toggle('show_chart'),
            show_stats=toggle('show_stats'),
        )
    except ValueError as exc:
        raise ValueError(f'{path}: {exc}') from exc
