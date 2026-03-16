import json
import re
import base64

from flask import Blueprint, request, jsonify
from app.models import (Animal, Matchup, Contestant, BracketPick,
                        ROUND_LABELS, ROUND_POINTS)
from app.routes.main import get_contestant_scores

api_bp = Blueprint('api', __name__)


def build_scan_prompt(matchups, animals):
    """Build a detailed Claude prompt that includes actual animal names for each matchup slot."""
    animal_by_id = {a.id: a for a in animals}

    lines = [
        "You are reading a hand-filled-out March Mammal Madness 2026 tournament bracket.",
        "",
        "For each matchup listed below, identify which animal the person picked as the winner.",
        "They may have circled a name, drawn an arrow, crossed out the loser, or written",
        "the winner's name in the slot that advances to the next round.",
        "",
        "Return ONLY a valid JSON object: {\"<matchup_id>\": <animal_id>, ...}",
        "Use integer IDs exactly as listed. Omit any matchup you cannot read confidently.",
        "",
        "ANIMAL ID REFERENCE:",
    ]

    for a in sorted(animals, key=lambda x: x.name):
        lines.append(f"  {a.id} = {a.name} (seed {a.seed}, {a.division})")

    lines.append("")
    lines.append("MATCHUPS BY DIVISION:")

    # Group matchups by division and round
    from collections import defaultdict
    by_div_round = defaultdict(lambda: defaultdict(list))
    for m in matchups:
        by_div_round[m.division][m.round_num].append(m)

    div_order = ['Library Legends', "That's So Metal", 'Money Mammals',
                 'Extinction Is Forever', 'Cross']

    for div in div_order:
        if div not in by_div_round:
            continue
        lines.append(f"\n--- {div.upper()} ---")
        for rn in sorted(by_div_round[div].keys()):
            for m in sorted(by_div_round[div][rn], key=lambda x: x.slot_num):
                eligible = m.eligible_animal_ids
                eligible_names = [
                    f"{animal_by_id[aid].name} (ID={aid})"
                    for aid in eligible if aid in animal_by_id
                ]
                label = ROUND_LABELS.get(rn, f'Round {rn}')

                if m.animal1_id and m.animal2_id:
                    a1 = animal_by_id[m.animal1_id]
                    a2 = animal_by_id[m.animal2_id]
                    lines.append(
                        f"  Matchup ID {m.id} [{label}]: "
                        f"{a1.name} (ID={a1.id}) vs {a2.name} (ID={a2.id})"
                    )
                elif m.animal1_id:
                    a1 = animal_by_id[m.animal1_id]
                    lines.append(
                        f"  Matchup ID {m.id} [{label}]: "
                        f"{a1.name} (ID={a1.id}) vs Wild Card winner — "
                        f"eligible: {', '.join(eligible_names)}"
                    )
                else:
                    lines.append(
                        f"  Matchup ID {m.id} [{label}, slot {m.slot_num}]: "
                        f"eligible: {', '.join(eligible_names)}"
                    )

    lines.append("")
    lines.append("Return a JSON object with TWO keys:")
    lines.append("  \"confident\": matchups you can read clearly {\"matchup_id\": animal_id, ...}")
    lines.append("  \"uncertain\": matchups where you made a best guess but aren't sure {\"matchup_id\": animal_id, ...}")
    lines.append("Omit matchups you cannot read at all.")
    lines.append("Example: {\"confident\": {\"1\": 3, \"2\": 7}, \"uncertain\": {\"9\": 3}}")

    return "\n".join(lines)


def pdf_to_image(pdf_bytes):
    """Convert first page of a PDF to PNG bytes using PyMuPDF."""
    import fitz  # PyMuPDF
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc[0]
    mat = fitz.Matrix(2, 2)  # 2x zoom for better resolution
    pix = page.get_pixmap(matrix=mat)
    return pix.tobytes("png"), "image/png"


def call_claude_vision(image_data, content_type, prompt):
    """Call Claude Vision and return (confident_picks, uncertain_picks) dicts of {matchup_id: animal_id}."""
    import anthropic

    # Claude Vision doesn't accept PDFs — convert to PNG first
    if content_type and 'pdf' in content_type.lower():
        image_data, content_type = pdf_to_image(image_data)

    img_b64 = base64.b64encode(image_data).decode()
    client = anthropic.Anthropic()

    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=2000,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": content_type or "image/jpeg",
                        "data": img_b64,
                    },
                },
                {"type": "text", "text": prompt},
            ],
        }],
    )

    response_text = response.content[0].text
    json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
    if not json_match:
        raise ValueError(f"No JSON found in Claude response: {response_text}")

    raw = json.loads(json_match.group())

    # Handle new two-key format {"confident": {...}, "uncertain": {...}}
    if 'confident' in raw or 'uncertain' in raw:
        confident = {int(k): int(v) for k, v in raw.get('confident', {}).items()}
        uncertain = {int(k): int(v) for k, v in raw.get('uncertain', {}).items()}
    else:
        # Fallback: old flat format — treat everything as confident
        confident = {int(k): int(v) for k, v in raw.items()}
        uncertain = {}

    return confident, uncertain


@api_bp.route('/scan-bracket', methods=['POST'])
def scan_bracket():
    """Accept an image, return {matchup_id: animal_id} JSON (does not save)."""
    f = request.files.get('image')
    if not f:
        return jsonify({'error': 'No image provided'}), 400

    try:
        import anthropic  # noqa — just check it's installed
    except ImportError:
        return jsonify({'error': 'anthropic package not installed'}), 500

    animals = Animal.query.all()
    matchups = Matchup.query.all()
    prompt = build_scan_prompt(matchups, animals)

    try:
        confident, uncertain = call_claude_vision(f.read(), f.content_type, prompt)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

    # Validate animal IDs are actually in eligible set for each matchup
    matchup_by_id = {m.id: m for m in matchups}
    result_confident = {}
    result_uncertain = {}
    for mid, aid in confident.items():
        m = matchup_by_id.get(mid)
        if m and aid in m.eligible_animal_ids:
            result_confident[str(mid)] = aid
    for mid, aid in uncertain.items():
        m = matchup_by_id.get(mid)
        if m and aid in m.eligible_animal_ids:
            result_uncertain[str(mid)] = aid

    return jsonify({
        'picks': result_confident,
        'uncertain': result_uncertain,
        'raw_count': len(confident) + len(uncertain),
        'valid_count': len(result_confident) + len(result_uncertain),
    })


@api_bp.route('/scores')
def scores():
    """Return JSON leaderboard data."""
    data = get_contestant_scores()
    out = []
    for row in data:
        out.append({
            'id': row['contestant'].id,
            'name': row['contestant'].name,
            'total': row['total'],
            'possible': row['possible'],
            'round_scores': {
                str(r): {
                    'earned': v['earned'],
                    'possible': v['possible'],
                    'label': ROUND_LABELS[r],
                    'points_per_win': ROUND_POINTS[r],
                }
                for r, v in row['round_scores'].items()
            },
        })
    return jsonify(out)
