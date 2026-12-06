"""Read-only teaching examples executed by the production recommender.

Every profile and rating here is constructed. Nothing is inserted into SQLite.
"""
from __future__ import annotations

from functools import lru_cache

from app.recommender import recommend, similarity_details
from evaluate import evaluate_ratings


def walkthrough_people():
    rows = [
        ('alex', 'Alex', [1, 3, 3, 5, None]),
        ('maya', 'Maya', [1, 4, 3, 4, 5]),
        ('sam', 'Sam', [2, 4, 4, 5, 5]),
        ('lee', 'Lee', [5, 3, 3, 1, 1]),
    ]
    return [dict(id=key, display_name=name, color='#47685B',
                 ratings={g: r for g, r in zip('ABCDE', values) if r is not None})
            for key, name, values in rows]


def walkthrough(scenario='standard'):
    people = walkthrough_people()
    if scenario == 'one_neighbor':
        del people[2]['ratings']['E']
    games = [dict(id=g, title='Game '+g, min_players=1, max_players=12, max_minutes=30) for g in 'ABCDE']
    constraints = dict(max_minutes=60, owned_only=True, available_game_ids=list('BCDE'),
                       avoid_dislikes=scenario == 'avoid_dislikes')
    result = recommend(games, people, people, constraints, include_explanations=True)
    # Keep prediction visible even when the group-level dislike filter removes E.
    unfiltered = recommend(games, people, people, {**constraints, 'avoid_dislikes':False}, include_explanations=True)
    target = next(r for r in unfiltered['recommendations'] if r['game_id']=='E')['members'][0]
    neighbors = []
    for other in people[1:]:
        detail = similarity_details(people[0]['ratings'], other['ratings'])
        mean = sum(other['ratings'].values()) / len(other['ratings'])
        rating = other['ratings'].get('E')
        eligible = detail['weight'] > 0 and rating is not None
        neighbors.append({**detail, 'name':other['display_name'], 'rating':rating,
                          'overall_mean':mean, 'candidate_eligible':eligible,
                          'weighted_deviation':detail['weight'] * (rating-mean) if eligible else None})
    return dict(people=people, games=games, constraints=constraints, result=result,
                target=target, neighbors=neighbors)


@lru_cache(maxsize=1)
def build_teaching_report():
    from app.demo_data import synthetic_users, GENERATION_SEED, SPLIT_SEED
    users = synthetic_users()
    evaluation = evaluate_ratings(users, test_fraction=.2, seed=SPLIT_SEED, include_predictions=True)
    return {
        'data_kind':'synthetic_teaching_examples',
        'disclaimer':'All demo ratings are constructed, not observations from real players. These results demonstrate calculations and the evaluation pipeline; they do not establish real-world accuracy.',
        'scenarios': {name:walkthrough(name) for name in ('standard','one_neighbor','avoid_dislikes')},
        'evaluation':evaluation,
        'simulation':{'generation_seed':GENERATION_SEED,'split_seed':SPLIT_SEED,
                      'user_count':len(users), 'item_count':len({g for u in users for g in u['ratings']}),
                      'ratings':users},
        'references':[
            {'label':'Resnick et al. (1994): GroupLens collaborative filtering', 'url':'https://doi.org/10.1145/192844.192905'},
            {'label':'Herlocker et al. (2004): Recommender evaluation', 'url':'https://doi.org/10.1145/963770.963772'},
        ],
    }
