from flask import Blueprint, render_template, request, redirect, url_for, flash
from app import db
from app.models import Matchup, Animal, ROUND_LABELS, ROUND_POINTS, DIVISIONS

admin_bp = Blueprint('admin', __name__)


def get_matchups_organized():
    """Return matchups grouped by division and round."""
    organized = {}

    # Per-division rounds 0-4
    for div in DIVISIONS:
        organized[div] = {}
        for rn in range(5):
            matchups = (Matchup.query
                        .filter_by(division=div, round_num=rn)
                        .order_by(Matchup.slot_num)
                        .all())
            if matchups:
                organized[div][rn] = matchups

    # Cross division: rounds 5 and 6
    organized['Cross'] = {}
    for rn in [5, 6]:
        matchups = (Matchup.query
                    .filter_by(division='Cross', round_num=rn)
                    .order_by(Matchup.slot_num)
                    .all())
        if matchups:
            organized['Cross'][rn] = matchups

    return organized


@admin_bp.route('/results', methods=['GET'])
def results():
    organized = get_matchups_organized()
    all_animals = Animal.query.order_by(Animal.division, Animal.seed, Animal.name).all()
    total_matchup_count = Matchup.query.count()
    return render_template(
        'admin/results.html',
        organized=organized,
        all_animals=all_animals,
        round_labels=ROUND_LABELS,
        round_points=ROUND_POINTS,
        divisions=DIVISIONS,
        total_matchup_count=total_matchup_count,
    )


@admin_bp.route('/results', methods=['POST'])
def save_result():
    matchup_id = request.form.get('matchup_id', type=int)
    winner_id = request.form.get('winner_id', type=int)

    matchup = Matchup.query.get_or_404(matchup_id)

    if winner_id == 0:
        matchup.winner_id = None
        flash(f'Winner cleared for matchup {matchup_id}.', 'info')
    else:
        # Validate the winner is eligible
        eligible = matchup.eligible_animal_ids
        if eligible and winner_id not in eligible:
            flash('That animal is not eligible for this matchup.', 'danger')
            return redirect(url_for('admin.results'))
        matchup.winner_id = winner_id
        animal = Animal.query.get(winner_id)
        flash(f'Winner saved: {animal.name if animal else winner_id}', 'success')

    db.session.commit()
    return redirect(url_for('admin.results') + f'#matchup-{matchup_id}')
