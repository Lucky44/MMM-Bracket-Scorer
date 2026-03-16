from datetime import datetime
from flask import Blueprint, render_template
from app.models import Contestant, Matchup, BracketPick, ROUND_LABELS, ROUND_POINTS

main_bp = Blueprint('main', __name__)


def get_contestant_scores():
    contestants = Contestant.query.all()
    matchups = Matchup.query.all()
    results = []

    for c in contestants:
        picks_by_matchup = {p.matchup_id: p for p in c.picks}
        round_scores = {r: {'earned': 0, 'possible': 0} for r in range(7)}

        for m in matchups:
            pts = m.points_value
            pick = picks_by_matchup.get(m.id)
            if m.winner_id:
                round_scores[m.round_num]['possible'] += pts
                if pick and pick.picked_animal_id == m.winner_id:
                    round_scores[m.round_num]['earned'] += pts

        total_earned = sum(v['earned'] for v in round_scores.values())
        total_possible = sum(v['possible'] for v in round_scores.values())

        results.append({
            'contestant': c,
            'round_scores': round_scores,
            'total': total_earned,
            'possible': total_possible,
        })

    return sorted(results, key=lambda x: x['total'], reverse=True)


@main_bp.route('/')
def index():
    scores = get_contestant_scores()
    matchups = Matchup.query.all()
    total_matchups = len(matchups)
    decided_matchups = sum(1 for m in matchups if m.winner_id is not None)
    progress_pct = round(decided_matchups / total_matchups * 100) if total_matchups else 0

    return render_template(
        'index.html',
        scores=scores,
        round_labels=ROUND_LABELS,
        total_matchups=total_matchups,
        decided_matchups=decided_matchups,
        progress_pct=progress_pct,
        now=datetime.utcnow(),
    )
