"""Seeded roster depth and day form; optional to preserve saved v1 events."""
from dataclasses import asdict
from math import isfinite

from .models import Runner, SKILLS
from .randomization import rng


def validate_dynamics(settings):
    numeric = ('opponent_runner_spread','opponent_skill_spread','day_sigma_base',
               'day_sigma_instability','exceptional_probability_base',
               'exceptional_probability_instability','exceptional_min_points',
               'exceptional_max_points','max_day_points','mistake_risk_multiplier',
               'mistake_loss_multiplier','comment_min_seconds','comment_fraction')
    numeric += ('opponent_team_spread',) if 'opponent_team_spread' in settings else ()
    for key in numeric:
        value = settings[key]
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value) or value < 0:
            raise ValueError(f'Ugyldig dynamikkparameter: {key}')
    if settings['exceptional_probability_base']+100*settings['exceptional_probability_instability'] > 1:
        raise ValueError('Ekstremdag-sannsynlighet kan ikke overstige 1.')
    if not settings['exceptional_min_points'] <= settings['exceptional_max_points'] <= settings['max_day_points']:
        raise ValueError('Ugyldige grenser for dagsform.')
    if not settings['specialties']:
        raise ValueError('Minst en spesialitet kreves.')
    for offsets in settings['specialties'].values():
        if set(offsets)-set(SKILLS) or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not isfinite(v) for v in offsets.values()):
            raise ValueError('Ugyldige spesialitetsvekter.')


def opponent_team_level(team, simulation, seed, relay_id, team_index):
    """One team-wide Gaussian offset per relay/seed, in skill points.

    Keep 1.8 for existing snapshots without the new setting. Individual runner
    depth remains separate; this offset moves the entire team together.
    """
    settings = simulation.get('dynamics') or {}
    spread = settings.get('opponent_team_spread', 1.8)
    return team['level'] + rng(seed, relay_id, 'club-form', team_index).gauss(0, spread)


def opponent_roster(specification, simulation, seed, relay_id, team_index, team):
    """Center runner quality within a team to keep its underlying tier.

    Individual quality is shared across skills, so it survives weighted averaging.
    Specialties create different strengths; clipping to 20..98 may shift the mean.
    Missing dynamics reproduces the original draws exactly for legacy configs.
    """
    settings = simulation.get('dynamics')
    level = opponent_team_level(team, simulation, seed, relay_id, team_index)
    depth = [0.0]*len(specification['legs'])
    if settings:
        quality_rng = rng(seed, relay_id, 'opponent-depth', team_index)
        depth = [quality_rng.gauss(0,settings['opponent_runner_spread']) for _ in depth]
        mean = sum(depth)/len(depth)
        depth = [value-mean for value in depth]
    roster = []
    for index,leg in enumerate(specification['legs']):
        g = rng(seed, relay_id, 'opponent', team_index, leg['number'])
        offsets = g.choice(list(settings['specialties'].values())) if settings else {}
        spread = settings['opponent_skill_spread'] if settings else 4
        skills = {key:round(max(20,min(98,g.gauss(level+depth[index]+offsets.get(key,0),spread))),2) for key in SKILLS}
        roster.append(asdict(Runner(
            f"fictional:{relay_id}:{team_index}:{leg['number']}",
            f"{team['name']} fiktiv løper {leg['number']}",
            category=specification['eligible_categories'][0] if specification['eligible_categories'] else 'herre',
            club=team['name'], form=round(g.uniform(-3,3),2), **skills)))
    return roster


def day_adjustment(runner, generator, settings):
    """Symmetric, bounded day form; unstable runners have wider tails.

    Gaussian sigma = base + (100-stability)*instability coefficient.
    Exceptional days add +/-uniform(min,max), then total is capped symmetrically.
    No adjustment is made to stored skills or season form.
    """
    if not settings:
        return generator.gauss(0,.8+(100-runner.stability)*.025)
    instability = 100-runner.stability
    delta = generator.gauss(0,settings['day_sigma_base']+instability*settings['day_sigma_instability'])
    chance = settings['exceptional_probability_base']+instability*settings['exceptional_probability_instability']
    if generator.random() < chance:
        delta += generator.choice((-1,1))*generator.uniform(settings['exceptional_min_points'],settings['exceptional_max_points'])
    return max(-settings['max_day_points'],min(settings['max_day_points'],delta))
