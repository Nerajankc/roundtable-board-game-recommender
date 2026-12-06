"""Print the paper's constructed example using the production recommender.

Run: python explain_scores.py. No database is read or changed.
"""
from app.teaching import walkthrough


def main():
    demo = walkthrough()
    print('ROUNDTABLE: REPRODUCIBLE RECOMMENDATION CALCULATION')
    print('Constructed data; not a real-user accuracy study. Matches Model lab and the paper.\n')
    print(f"{'Player':<9} {'A':>4} {'B':>4} {'C':>4} {'D':>4} {'E':>9} {'Mean':>8}")
    for person in demo['people']:
        r = person['ratings']
        values = ' '.join(f'{r[g]:>4}' for g in 'ABCD')
        print(f"{person['display_name']:<9} {values} {str(r.get('E', 'Unknown')):>9} {sum(r.values())/len(r):>8.3f}")
    print('\n1. SIMILARITY TO ALEX (co-rated A-D only)')
    for n in demo['neighbors']:
        print(f"{n['name']}: Pearson={n['pearson']:.9f}; shared={n['overlap']}; "
              f"weight={n['weight']:.9f}; weighted deviation={n['weighted_deviation']}")
    print('Alex/Maya: Pearson = 6 / sqrt(8*6) = 0.866025404.')
    print('Weight = positive Pearson * overlap/(overlap+5). Lee has -1 and is excluded.')
    print('\n2. PREDICT ALEX GAME E')
    t = demo['target']['explanation']
    print('Prediction = user mean + sum(weight * (neighbor rating - neighbor overall mean))/sum(weight)')
    print(f"= {t['user_mean']:.9f} + {t['weighted_deviation_sum']:.9f}/{t['weight_sum']:.9f}")
    print(f"= {t['raw_prediction']:.12f}; saved score = {demo['target']['score']:.6f}/5")
    print(f"Uses {t['used_neighbor_count']} neighbors; minimum {t['min_overlap']} shared games each.")
    print('A rating estimate is not a probability. Existing ratings override estimates.')
    print('\n3. GROUP RANKING (available Games B-E)')
    for rank, r in enumerate(demo['result']['recommendations'],1):
        print(f"{rank}. {r['game_id']}: known fans={r['known_fan_count']}, estimated fans={r['estimated_fan_count']}, "
              f"dislikes={r['dislike_count']}, supported={r['coverage']}/4, mean={r['mean_score']:.6f}")
    print('Sort: most fans, fewest explicit dislikes, most supported scores, highest mean, game ID.')
    print('\n4. COUNTERFACTUALS')
    one = walkthrough('one_neighbor')['target']
    print(f"Remove Sam E: Alex E = {one['score']} ({one['source']}). One neighbor is insufficient.")
    veto = walkthrough('avoid_dislikes')['result']
    print('Avoid strong dislikes: '+', '.join(r['game_id'] for r in veto['recommendations']))
    print('\nGenerate graphs/CSVs: python analyze_demo.py --output-dir academic-evidence')
    print('No personal database records are used or modified.')


if __name__ == '__main__':
    main()
