"""Public, NiceGUI-independent API for notebooks and the application."""
from .models import Runner, SKILLS
from .randomization import rng
from .database import examples, validate_roster
from .season import new_season
from .racing import performance, ranked, simulate_trial
from .analysis import comparison, time_text
from .storage import Store

from .competition import create_event, ensure_event, configure_teams, load_competition
from .competition_selection import confirm_event_lineup, selection_report
from .competition_relay import simulate_event_stage
from .competition_analysis import relay_analysis

from .incidents import load_incidents, pending_incident, resolve_incident
