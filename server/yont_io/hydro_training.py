"""Bounded parser for labeled hydro replay windows."""

import csv
import hashlib
import io
from dataclasses import dataclass

_MAX_BYTES = 1024 * 1024
_MAX_ROWS = 4096
_MIN_EPISODES = 10


@dataclass(frozen=True)
class UploadedWindow:
    line: int
    fields: tuple[float, ...]
    label: bool


def _integer(value):
    if len(value) > 18 or not value.isascii() or not value.isdecimal():
        raise ValueError('episode, start and end must be nonnegative relative integers')
    return int(value)


def parse_replay_csv(csv_text, feature_names):
    """Return a raw checksum and disjoint groups in chronological order, with caller IDs removed."""
    if not isinstance(csv_text, str) or not csv_text:
        raise ValueError('A nonempty UTF-8 replay CSV is required')
    if len(csv_text) > _MAX_BYTES:
        raise ValueError('Replay CSV exceeds the 1 MiB UTF-8 limit')
    try:
        contents = csv_text.encode('utf-8')
    except UnicodeError:
        raise ValueError('Replay CSV must be valid UTF-8') from None
    if len(contents) > _MAX_BYTES:
        raise ValueError('Replay CSV exceeds the 1 MiB UTF-8 limit')

    reader = csv.reader(io.StringIO(csv_text.removeprefix('\ufeff'), newline=''), strict=True)
    expected_header = ['episode', 'start', 'end', 'label', *feature_names]
    episode_groups = []
    previous_episode = None
    previous_end = 0
    finished_episodes = set()
    try:
        if next(reader, None) != expected_header:
            raise ValueError(f'Expected exactly this replay CSV header: {",".join(expected_header)}')
        for row_count, row in enumerate(reader, start=1):
            line = reader.line_num
            if row_count > _MAX_ROWS:
                raise ValueError('Replay CSV exceeds 4096 data rows')
            if len(row) != len(expected_header):
                raise ValueError(f'Line {line}: incorrect number of CSV columns')
            try:
                episode, start, end = map(_integer, row[:3])
            except ValueError as error:
                raise ValueError(f'Line {line}: {error}') from None
            if start >= end or start < previous_end:
                raise ValueError(f'Line {line}: windows must be chronological, nonempty and nonoverlapping')
            if row[3] not in ('0', '1'):
                raise ValueError(f'Line {line}: label must be 0 or 1')
            try:
                fields = tuple(float(value) for value in row[4:])
            except (ValueError, OverflowError):
                raise ValueError(f'Line {line}: all features must be numeric') from None
            if episode != previous_episode:
                if episode in finished_episodes:
                    raise ValueError(f'Line {line}: an episode may occur in only one contiguous group')
                finished_episodes.add(episode)
                episode_groups.append([])
            episode_groups[-1].append(UploadedWindow(line, fields, row[3] == '1'))
            previous_episode, previous_end = episode, end
    except csv.Error:
        raise ValueError(f'Line {reader.line_num}: malformed replay CSV') from None
    if len(episode_groups) < _MIN_EPISODES:
        raise ValueError('Replay CSV requires at least 10 independent episodes')
    return hashlib.sha256(contents).hexdigest(), episode_groups
