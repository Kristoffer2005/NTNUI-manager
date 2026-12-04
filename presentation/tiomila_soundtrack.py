from nicegui import ui


def unlock_six_team_song(event):
    """Remember when one relay reaches six teams and report a change."""
    if event.get('six_team_relay_song_unlocked'):
        return False
    if not any(len(relay['team_names']) >= 6 for relay in event['relays'].values()):
        return False
    event['six_team_relay_song_unlocked'] = True
    return True


class TiomilaSoundtrack(ui.element, component='tiomila_soundtrack.js'):
    def __init__(self, default_track: str, lead_track: str, chase_tracks: list[str], six_team_track: str):
        super().__init__()
        # Relative URLs also work when the manager is served under a prefix.
        self._default_tracks = [default_track.lstrip('/')]
        self._lead_tracks = [lead_track.lstrip('/')]
        self._chase_tracks = [track.lstrip('/') for track in chase_tracks]
        self._six_team_tracks = [six_team_track.lstrip('/')]
        self.props['tracks'] = self._default_tracks

    def update_race(self, event):
        tracks = self._default_tracks
        if event.get('six_team_relay_song_unlocked'):
            tracks = self._six_team_tracks
        else:
            ongoing = [
                relay for relay_id, relay in event['relays'].items()
                if 0 < len(relay['stages']) < len(event['config']['relays'][relay_id]['legs'])
            ]
            if ongoing:
                leading = any(
                    row['rank'] == 1 and row['team'] in relay['team_names']
                    for relay in ongoing for row in relay['stages'][-1]
                )
                tracks = self._lead_tracks if leading else self._chase_tracks
        if self.props['tracks'] != tracks:
            self.props['tracks'] = tracks
