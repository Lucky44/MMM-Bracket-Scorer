from flask import (Blueprint, render_template, request, redirect,
                   url_for, flash, Response, abort)
from app import db
from app.models import (Contestant, Matchup, BracketPick, Animal,
                        ROUND_LABELS, ROUND_POINTS, DIVISIONS)

brackets_bp = Blueprint('brackets', __name__)


def build_organized_matchups():
    """Return matchups grouped by division → round for templates.
    Wild Card gets its own top-level key 'Wild Card'."""
    organized = {}

    # Wild Card tab (round_num=0, only in That's So Metal)
    wc_matchups = (Matchup.query
                   .filter_by(round_num=0)
                   .order_by(Matchup.slot_num)
                   .all())
    if wc_matchups:
        organized['Wild Card'] = {0: wc_matchups}

    for div in DIVISIONS:
        organized[div] = {}
        for rn in range(1, 5):  # skip round 0 (Wild Card handled above)
            matchups = (Matchup.query
                        .filter_by(division=div, round_num=rn)
                        .order_by(Matchup.slot_num)
                        .all())
            if matchups:
                organized[div][rn] = matchups

    organized['Cross'] = {}
    for rn in [5, 6]:
        matchups = (Matchup.query
                    .filter_by(division='Cross', round_num=rn)
                    .order_by(Matchup.slot_num)
                    .all())
        if matchups:
            organized['Cross'][rn] = matchups

    return organized


def compute_contestant_score(contestant):
    """Return (total_earned, total_possible, picks_by_matchup)."""
    picks_by_matchup = {p.matchup_id: p for p in contestant.picks}
    matchups = Matchup.query.all()
    total_earned = 0
    total_possible = 0
    for m in matchups:
        if m.winner_id:
            total_possible += m.points_value
            pick = picks_by_matchup.get(m.id)
            if pick and pick.picked_animal_id == m.winner_id:
                total_earned += m.points_value
    return total_earned, total_possible, picks_by_matchup


@brackets_bp.route('/')
def list_contestants():
    contestants = Contestant.query.order_by(Contestant.name).all()
    matchups = Matchup.query.all()
    total_matchups = len(matchups)

    rows = []
    for c in contestants:
        earned, possible, picks_by_matchup = compute_contestant_score(c)
        total_picks = sum(1 for p in c.picks if p.picked_animal_id is not None)
        pct_complete = round(total_picks / total_matchups * 100) if total_matchups else 0
        rows.append({
            'contestant': c,
            'earned': earned,
            'possible': possible,
            'total_picks': total_picks,
            'pct_complete': pct_complete,
        })

    rows.sort(key=lambda x: x['earned'], reverse=True)

    decided = sum(1 for m in matchups if m.winner_id is not None)

    return render_template(
        'brackets/list.html',
        rows=rows,
        total_matchups=total_matchups,
        decided_matchups=decided,
    )


@brackets_bp.route('/add', methods=['POST'])
def add_contestant():
    name = request.form.get('name', '').strip()
    if not name:
        flash('Name cannot be empty.', 'danger')
        return redirect(url_for('brackets.list_contestants'))

    existing = Contestant.query.filter_by(name=name).first()
    if existing:
        flash(f'A contestant named "{name}" already exists.', 'warning')
        return redirect(url_for('brackets.list_contestants'))

    c = Contestant(name=name)
    db.session.add(c)
    db.session.commit()

    # If an image was uploaded with the add form, scan it immediately
    image = request.files.get('image')
    if image and image.filename:
        filled, errors = _scan_and_save(c.id, image)
        if errors:
            flash(f'Added "{name}". Scan had issues: {errors}', 'warning')
        else:
            flash(f'Added "{name}" and scanned {filled} picks — review below.', 'success')
        return redirect(url_for('brackets.detail', contestant_id=c.id))

    flash(f'Contestant "{name}" added.', 'success')
    return redirect(url_for('brackets.entry', contestant_id=c.id))


def _scan_and_save(contestant_id, image_file):
    """Call Claude Vision on image_file and upsert picks for contestant_id.
    Returns (filled_count, error_string_or_None)."""
    from app.routes.api import build_scan_prompt, call_claude_vision
    from app.models import Animal, Matchup

    try:
        import anthropic  # noqa
    except ImportError:
        return 0, 'anthropic package not installed'

    animals = Animal.query.all()
    matchups = Matchup.query.all()
    prompt = build_scan_prompt(matchups, animals)

    try:
        img_data = image_file.read()
        confident, uncertain = call_claude_vision(img_data, image_file.content_type, prompt)
    except Exception as e:
        return 0, str(e)

    matchup_by_id = {m.id: m for m in matchups}
    existing_picks = {p.matchup_id: p
                      for p in BracketPick.query.filter_by(contestant_id=contestant_id).all()}

    filled = 0
    for picks_dict, is_uncertain in [(confident, False), (uncertain, True)]:
        for mid, aid in picks_dict.items():
            m = matchup_by_id.get(mid)
            if not m or aid not in m.eligible_animal_ids:
                continue
            if mid in existing_picks:
                existing_picks[mid].picked_animal_id = aid
                existing_picks[mid].is_uncertain = is_uncertain
            else:
                db.session.add(BracketPick(
                    contestant_id=contestant_id,
                    matchup_id=mid,
                    picked_animal_id=aid,
                    is_uncertain=is_uncertain,
                ))
            filled += 1

    db.session.commit()
    return filled, None


@brackets_bp.route('/<int:contestant_id>/clear-picks', methods=['POST'])
def clear_picks(contestant_id):
    """Delete all picks for a contestant so they can be re-scanned."""
    contestant = Contestant.query.get_or_404(contestant_id)
    BracketPick.query.filter_by(contestant_id=contestant_id).delete()
    db.session.commit()
    flash(f'All picks cleared for {contestant.name}.', 'info')
    return redirect(url_for('brackets.detail', contestant_id=contestant_id))


@brackets_bp.route('/<int:contestant_id>/scan', methods=['POST'])
def scan_bracket(contestant_id):
    """Scan a bracket image and save picks directly, then redirect to detail."""
    contestant = Contestant.query.get_or_404(contestant_id)
    image = request.files.get('image')
    if not image or not image.filename:
        flash('No image file provided.', 'danger')
        return redirect(url_for('brackets.detail', contestant_id=contestant_id))

    filled, error = _scan_and_save(contestant_id, image)
    if error:
        flash(f'Scan failed: {error}', 'danger')
    else:
        flash(f'Scanned {filled} picks for {contestant.name} — review below and fix any errors.', 'success')

    return redirect(url_for('brackets.detail', contestant_id=contestant_id))


@brackets_bp.route('/delete/<int:contestant_id>', methods=['POST'])
def delete_contestant(contestant_id):
    c = Contestant.query.get_or_404(contestant_id)
    name = c.name
    db.session.delete(c)
    db.session.commit()
    flash(f'Contestant "{name}" deleted.', 'info')
    return redirect(url_for('brackets.list_contestants'))


@brackets_bp.route('/<int:contestant_id>')
def detail(contestant_id):
    contestant = Contestant.query.get_or_404(contestant_id)
    organized = build_organized_matchups()
    earned, possible, picks_by_matchup = compute_contestant_score(contestant)

    return render_template(
        'brackets/detail.html',
        contestant=contestant,
        organized=organized,
        picks_by_matchup=picks_by_matchup,
        total_earned=earned,
        total_possible=possible,
        round_labels=ROUND_LABELS,
        round_points=ROUND_POINTS,
        divisions=DIVISIONS,
    )


@brackets_bp.route('/<int:contestant_id>/entry', methods=['GET'])
def entry(contestant_id):
    contestant = Contestant.query.get_or_404(contestant_id)
    organized = build_organized_matchups()
    picks_by_matchup = {p.matchup_id: p for p in contestant.picks}

    return render_template(
        'brackets/entry.html',
        contestant=contestant,
        organized=organized,
        picks_by_matchup=picks_by_matchup,
        round_labels=ROUND_LABELS,
        divisions=DIVISIONS,
    )


@brackets_bp.route('/<int:contestant_id>/entry', methods=['POST'])
def save_entry(contestant_id):
    contestant = Contestant.query.get_or_404(contestant_id)

    # Build a map of existing picks for fast lookup
    existing_picks = {p.matchup_id: p for p in contestant.picks}

    saved = 0
    for key, val in request.form.items():
        if not key.startswith('pick_'):
            continue
        try:
            matchup_id = int(key[5:])
        except ValueError:
            continue

        animal_id = None
        if val and val != '0':
            try:
                animal_id = int(val)
            except ValueError:
                continue

        if matchup_id in existing_picks:
            pick = existing_picks[matchup_id]
            pick.picked_animal_id = animal_id
        else:
            pick = BracketPick(
                contestant_id=contestant_id,
                matchup_id=matchup_id,
                picked_animal_id=animal_id,
            )
            db.session.add(pick)

        saved += 1

    db.session.commit()
    flash(f'Saved {saved} picks for {contestant.name}.', 'success')
    return redirect(url_for('brackets.detail', contestant_id=contestant_id))


@brackets_bp.route('/missing-picks-report')
def missing_picks_report():
    """Generate a DOCX listing every contestant's unread/missing picks."""
    from docx import Document
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    import io
    from datetime import datetime

    contestants = Contestant.query.order_by(Contestant.name).all()
    all_matchups = Matchup.query.order_by(Matchup.division, Matchup.round_num, Matchup.slot_num).all()
    matchup_by_id = {m.id: m for m in all_matchups}

    doc = Document()

    # Title
    title = doc.add_heading('MMM 2026 — Missing / Unreadable Picks', level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        f'Generated {datetime.now().strftime("%B %d, %Y at %I:%M %p")} — '
        'Fill in these picks manually.'
    ).alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph()

    any_issues = False

    for contestant in contestants:
        picks_map = {p.matchup_id: p for p in contestant.picks.all()}
        missing = [m for m in all_matchups
                   if m.id not in picks_map or picks_map[m.id].picked_animal_id is None]
        uncertain = [m for m in all_matchups
                     if m.id in picks_map
                     and picks_map[m.id].picked_animal_id is not None
                     and picks_map[m.id].is_uncertain]

        if not missing and not uncertain:
            continue

        any_issues = True
        doc.add_heading(contestant.name, level=1)

        def matchup_desc(m):
            if m.animal1 and m.animal2:
                return f'{m.animal1.name} vs {m.animal2.name}'
            elif m.animal1:
                return f'{m.animal1.name} vs Wild Card winner'
            else:
                eligible = m.get_eligible_animals()
                return f'Eligible: {", ".join(a.name for a in eligible)}'

        if missing:
            doc.add_paragraph('Missing picks (no answer recorded):').bold = True
            for m in missing:
                label = ROUND_LABELS.get(m.round_num, f'Round {m.round_num}')
                p = doc.add_paragraph(style='List Bullet')
                p.add_run(f'{m.division} — {label}: ').bold = True
                p.add_run(matchup_desc(m))

        if uncertain:
            doc.add_paragraph('Uncertain picks (AI guessed — please verify):').bold = True
            for m in uncertain:
                label = ROUND_LABELS.get(m.round_num, f'Round {m.round_num}')
                pick = picks_map[m.id]
                p = doc.add_paragraph(style='List Bullet')
                p.add_run(f'{m.division} — {label}: ').bold = True
                p.add_run(f'{matchup_desc(m)} — AI guessed: {pick.picked_animal.name}')

        doc.add_paragraph()  # spacer between contestants

    if not any_issues:
        doc.add_paragraph('All contestants have picks entered for every matchup — no issues found.')

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    return Response(
        buf.read(),
        mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        headers={
            'Content-Disposition': 'attachment; filename=MMM2026_missing_picks.docx'
        },
    )


@brackets_bp.route('/<int:contestant_id>/pdf')
def export_pdf(contestant_id):
    contestant = Contestant.query.get_or_404(contestant_id)
    organized = build_organized_matchups()
    earned, possible, picks_by_matchup = compute_contestant_score(contestant)

    html_content = render_template(
        'brackets/detail.html',
        contestant=contestant,
        organized=organized,
        picks_by_matchup=picks_by_matchup,
        total_earned=earned,
        total_possible=possible,
        round_labels=ROUND_LABELS,
        round_points=ROUND_POINTS,
        divisions=DIVISIONS,
        pdf_mode=True,
    )

    try:
        from weasyprint import HTML
        pdf_bytes = HTML(string=html_content).write_pdf()
        return Response(
            pdf_bytes,
            mimetype='application/pdf',
            headers={
                'Content-Disposition': f'attachment; filename=bracket_{contestant.name.replace(" ", "_")}.pdf'
            },
        )
    except Exception as e:
        flash(f'PDF export failed: {e}', 'danger')
        return redirect(url_for('brackets.detail', contestant_id=contestant_id))
