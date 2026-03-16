import json
from datetime import datetime
from app import db

ROUND_POINTS = {0: 1, 1: 1, 2: 2, 3: 3, 4: 5, 5: 8, 6: 13}
ROUND_LABELS = {
    0: 'Wild Card',
    1: 'Round 1',
    2: 'Round 2',
    3: 'Round 3',
    4: 'Division Final',
    5: 'Semifinal',
    6: 'Championship',
}
DIVISIONS = ['Library Legends', "That's So Metal", 'Money Mammals', 'Extinction Is Forever']


class Animal(db.Model):
    __tablename__ = 'animal'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    seed = db.Column(db.String(10), nullable=False)  # '1'..'16' or 'WC'
    division = db.Column(db.String(100), nullable=False)

    def __repr__(self):
        return f'<Animal {self.name} ({self.seed}) [{self.division}]>'


class Matchup(db.Model):
    __tablename__ = 'matchup'

    id = db.Column(db.Integer, primary_key=True)
    division = db.Column(db.String(100), nullable=False)
    round_num = db.Column(db.Integer, nullable=False)  # 0-6
    slot_num = db.Column(db.Integer, nullable=False)

    animal1_id = db.Column(db.Integer, db.ForeignKey('animal.id'), nullable=True)
    animal2_id = db.Column(db.Integer, db.ForeignKey('animal.id'), nullable=True)
    winner_id = db.Column(db.Integer, db.ForeignKey('animal.id'), nullable=True)

    # JSON list of Animal IDs that could possibly appear in this matchup
    eligible_ids = db.Column(db.Text, nullable=True)

    animal1 = db.relationship('Animal', foreign_keys=[animal1_id])
    animal2 = db.relationship('Animal', foreign_keys=[animal2_id])
    winner = db.relationship('Animal', foreign_keys=[winner_id])

    @property
    def points_value(self):
        return ROUND_POINTS[self.round_num]

    @property
    def eligible_animal_ids(self):
        if self.eligible_ids:
            return json.loads(self.eligible_ids)
        return []

    def get_eligible_animals(self):
        """Return Animal objects for eligible_ids."""
        ids = self.eligible_animal_ids
        if not ids:
            return []
        return Animal.query.filter(Animal.id.in_(ids)).order_by(Animal.seed, Animal.name).all()

    def display_label(self):
        """Human-readable label for the matchup."""
        if self.animal1 and self.animal2:
            return f"{self.animal1.name} vs {self.animal2.name}"
        if self.animal1:
            return f"{self.animal1.name} vs TBD"
        return f"Slot {self.slot_num} — TBD vs TBD"

    def __repr__(self):
        return f'<Matchup {self.division} R{self.round_num} S{self.slot_num}>'


class Contestant(db.Model):
    __tablename__ = 'contestant'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    picks = db.relationship('BracketPick', back_populates='contestant',
                            cascade='all, delete-orphan', lazy='dynamic')

    def __repr__(self):
        return f'<Contestant {self.name}>'


class BracketPick(db.Model):
    __tablename__ = 'bracket_pick'

    id = db.Column(db.Integer, primary_key=True)
    contestant_id = db.Column(db.Integer, db.ForeignKey('contestant.id'), nullable=False)
    matchup_id = db.Column(db.Integer, db.ForeignKey('matchup.id'), nullable=False)
    picked_animal_id = db.Column(db.Integer, db.ForeignKey('animal.id'), nullable=True)

    is_uncertain = db.Column(db.Boolean, default=False, nullable=False, server_default='0')

    contestant = db.relationship('Contestant', back_populates='picks')
    matchup = db.relationship('Matchup')
    picked_animal = db.relationship('Animal', foreign_keys=[picked_animal_id])

    __table_args__ = (
        db.UniqueConstraint('contestant_id', 'matchup_id', name='uq_contestant_matchup'),
    )

    @property
    def is_correct(self):
        if self.matchup.winner_id is None or self.picked_animal_id is None:
            return None
        return self.picked_animal_id == self.matchup.winner_id

    @property
    def points_earned(self):
        if self.is_correct:
            return self.matchup.points_value
        return 0

    def __repr__(self):
        return f'<BracketPick contestant={self.contestant_id} matchup={self.matchup_id}>'
