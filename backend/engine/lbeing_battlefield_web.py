from .LBeing import LBeing, Bullet, Vect2D
from random import Random
import os


def generate_walls(dimX, dimY, seed=None):
    """
    P3 — Genera il layout degli ostacoli (muri) per il campo di battaglia.

    I muri sono generati una sola volta per campo e restano stabili tra i round
    (resetStage non li rigenera): la geometria dell'arena è quindi studiable
    dagli studenti durante la partita.

    Layout point-symmetric: i segmenti sono generati nella prima metà del campo
    (righe [0, dimY//2)) e replicati con la trasformazione
    (x, y) -> (dimY-1-x, dimX-1-y) (simmetria rispetto al centro). Le due metà
    del campo hanno esattamente gli stessi ostacoli: nessuna avvantaggia l'altra.
    """
    rng = Random(seed) if seed is not None else Random()
    walls = set()
    # Densità contenuta: ~1 segmento ogni 120 celle (minimo 4), lunghezza 2-4 celle.
    n_segments = max(4, (dimX * dimY) // 120)
    half = dimY // 2  # righe della "metà di generazione"; l'altra metà è specchio
    for _ in range(n_segments):
        length = rng.randint(2, 4)
        if rng.random() < 0.5:
            # segmento verticale: non oltrepassa la linea mediana del campo
            length = min(length, half)
            if length > 0:
                row = rng.randint(0, half - length)
                col = rng.randint(0, dimX - 1)
                cells = [(row + i, col) for i in range(length)]
            else:
                cells = []
        else:
            # segmento orizzontale
            length = min(length, dimX)
            row = rng.randint(0, max(0, half - 1))
            col = rng.randint(0, dimX - length)
            cells = [(row, col + i) for i in range(length)]
        for x, y in cells:
            walls.add((x, y))
            walls.add((dimY - 1 - x, dimX - 1 - y))  # specchio puntuale
    return walls


class LBeingBattleFieldWeb(object):
    """
    Versione Web del campo di battaglia.
    Invece di stampare a video, mantiene lo stato e lo restituisce come dizionario JSON-serializzabile.
    """
    def __init__(self, dimX=40, dimY=20, lbeingA=None, lbeingB=None, with_walls=False):
        self.dimX = dimX
        self.dimY = dimY
        # self.space non serve più per il rendering testuale, ma lo manteniamo per la logica di collisione
        # che si basa su self.space[x][y]
        self.element = ' '
        self.space = self.createSpace()

        # P3 — Ostacoli (muri): generati una sola volta per campo e stabili tra
        # i round. Default disattivato per retrocompatibilità (i test del motore
        # dipendono da movimenti esatti); l'app web li abilita.
        self.walls = generate_walls(dimX, dimY) if with_walls else set()

        self.lbeingA = lbeingA if lbeingA else LBeing("A", 10, 10)
        self.lbeingB = lbeingB if lbeingB else LBeing("B", 5, 5)
        
        # State tracking extension: HP reali (3 colpi per distruggere un tank)
        self.status = {
            "A": {"alive": True, "hp": 3},
            "B": {"alive": True, "hp": 3}
        }

        self.bullets = []
        self.endStage = False
        self.events = [] # Lista di eventi audio/video (es. "fire", "hit")

    def createSpace(self):
        space = [[]] * self.dimY
        for row in range(self.dimY):
            space[row] = [self.element] * self.dimX
        return space

    def clearSpace(self):
        self.space = self.createSpace()

    def is_wall(self, x, y):
        """P3 — True se la cella (x=riga, y=colonna) contiene un muro."""
        return (x, y) in self.walls

    def _respawn_off_wall(self, lbeing):
        """
        P3 — Protezione spawn: se un tank nasce sulla cella di un muro viene
        riposizionato sulla prima cella libera (scansione row-major,
        deterministica). Con il generatore di default esistono sempre celle
        libere; nel caso limite "campo tutto muro" (possibile solo nei test)
        il tank resta dov'è.
        """
        x = lbeing.getPos().getX()
        y = lbeing.getPos().getY()
        if not self.is_wall(x, y):
            return
        for row in range(self.dimY):
            for col in range(self.dimX):
                if not self.is_wall(row, col):
                    lbeing.setPos(Vect2D(row, col))
                    return

    def resetStage(self):
        self.lbeingA.reset(self.dimX, self.dimY)
        self.lbeingB.reset(self.dimX, self.dimY)
        # P3 — I muri restano stabili tra i round; i tank non nascono su un muro.
        self._respawn_off_wall(self.lbeingA)
        self._respawn_off_wall(self.lbeingB)
        self.bullets = []
        self.endStage = False
        self.events = []
        self.status = {
            "A": {"alive": True, "hp": 3},
            "B": {"alive": True, "hp": 3}
        }

    def get_state(self):
        """
        Restituisce lo stato corrente del gioco come dizionario.
        Convention: cols = numero di colonne (orizzontale), rows = numero di righe.
        """
        return {
            "cols": self.dimX,
            "rows": self.dimY,
            # P3 — Muri: lista ordinata di coppie [x=riga, y=colonna]
            "walls": [[x, y] for x, y in sorted(self.walls)],
            "lbeingA": {
                "x": self.lbeingA.getPos().getX(),
                "y": self.lbeingA.getPos().getY(),
                "direction": self.lbeingA.getDirection(), # [delta_riga, delta_col]
                "score": self.lbeingA.getScore(),
                "shape": self.lbeingA.shape,
                "alive": self.status["A"]["alive"],
                "hp": self.status["A"]["hp"],
                "maxHp": 3
            },
            "lbeingB": {
                "x": self.lbeingB.getPos().getX(),
                "y": self.lbeingB.getPos().getY(),
                "direction": self.lbeingB.getDirection(),
                "score": self.lbeingB.getScore(),
                "shape": self.lbeingB.shape,
                "alive": self.status["B"]["alive"],
                "hp": self.status["B"]["hp"],
                "maxHp": 3
            },
            "bullets": [
                {"x": b.getPos().getX(), "y": b.getPos().getY(), "shape": b.shape} for b in self.bullets
            ],
            "events": list(self.events), # Copia degli eventi
            "endStage": self.endStage
        }

    def clear_events(self):
        self.events = []

    def update_logic(self):
        """
        Esegue un tick di aggiornamento della logica del campo (fisica proiettili, collisioni).
        Da chiamare dopo che i tank si sono mossi.
        """
        # 1. Aggiorna posizione tank nella griglia (necessario per collisione proiettili)
        # Nota: LBeing.print() scrive su self.space
        # I tank hanno già il wrapping toroidale nel loro metodo __checkBound()
        self.lbeingA.print(self.space)
        self.lbeingB.print(self.space)
        
        # 2. Muove proiettili e controlla collisioni.
        #    Logica a due passaggi:
        #    a) ogni proiettile fuori campo viene scartato;
        #    b) i proiettili per cella: >=2 proiettili nella stessa cella -> clash
        #       (tutti rimossi + evento "bullet_clash"); 1 proiettile -> controllo tank.
        bullets_to_remove = []
        in_bounds_bullets = []
        for bullet in self.bullets:
            bulletVisible, pos = bullet.move(self.dimX, self.dimY)
            if not bulletVisible:
                bullets_to_remove.append(bullet)
                continue
            x = bullet.getPos().getX()
            y = bullet.getPos().getY()
            # Safety: check bounds before array access (bullets don't wrap, they disappear)
            if 0 <= x < self.dimY and 0 <= y < self.dimX:
                # P3 — I muri assorbono i proiettili: un proiettile che entra
                # in una cella con un muro viene distrutto.
                if self.is_wall(x, y):
                    bullets_to_remove.append(bullet)
                else:
                    in_bounds_bullets.append(bullet)
            else:
                bullets_to_remove.append(bullet)

        # Raggruppa i proiettili in-bounds per cella (x=riga, y=colonna)
        cells = {}
        for bullet in in_bounds_bullets:
            key = (bullet.getPos().getX(), bullet.getPos().getY())
            cells.setdefault(key, []).append(bullet)

        for (x, y), group in cells.items():
            owners = {getattr(b, "owner", None) for b in group}
            if len(group) >= 2 and len(owners - {None}) >= 2:
                # Clash tra proiettili di shooter DIVERSI: si annullano tutti.
                # I proiettili dello stesso shooter possono sovrapporsi (es. "fire fire fire").
                bullets_to_remove.extend(group)
                self.space[x][y] = ' '
                self.events.append({"type": "bullet_clash", "x": x, "y": y})
                continue

            # Un solo shooter nella cella: ogni proiettile colpisce il tank se presente
            cell_content = self.space[x][y]
            if cell_content in (self.lbeingA.shape, self.lbeingB.shape):
                target = "A" if cell_content == self.lbeingA.shape else "B"
                for bullet in group:
                    self._damage_lbeing(target, getattr(bullet, "owner", None))
                    bullets_to_remove.append(bullet)
            else:
                # cella vuota: disegna solo il primo proiettile (gli altri sovrapposti restano invisibili)
                self.space[x][y] = group[0].shape

        for b in bullets_to_remove:
            if b in self.bullets:
                self.bullets.remove(b)

    def _damage_lbeing(self, target, attacker):
        """
        Applica 1 punto di danno a un LBeing. Se gli HP arrivano a 0 il tank
        viene distrutto: fine stage, punteggio all'attaccante, evento 'destroyed'.
        """
        if not self.status[target]["alive"]:
            return
        self.status[target]["hp"] -= 1
        hp = self.status[target]["hp"]
        if hp > 0:
            self.events.append({"type": "hit", "target": target, "hp": hp})
        else:
            self.status[target]["alive"] = False
            if attacker in ("A", "B"):
                (self.lbeingA if attacker == "A" else self.lbeingB).incScore()
            self.endStage = True
            self.events.append({"type": "destroyed", "target": target})

    # I metodi di movimento LBeing (lbeingMove, lbeingTurn, fireBullet) 
    # devono essere simili all'originale ma senza print e popolando self.events

    def _wall_blocks_move(self, lbeing, displacement):
        """
        P3 — True se muovere il tank porterebbe sulla cella di un muro.
        Calcola la cella di destinazione replicando esattamente la semantica
        di wrapping di LBeing.__checkBound (correzione singola), così questo
        controllo non può mai divergere dalla posizione reale dopo il move.
        """
        disp = int(displacement)
        pos = lbeing.getPos()
        direction = lbeing.getDirection()
        tx = pos.getX() + direction[0] * disp
        ty = pos.getY() + direction[1] * disp
        # Wrapping identico a LBeing.__checkBound: X = righe (modulo dimY),
        # Y = colonne (modulo dimX)
        if tx >= self.dimY:
            tx = 0
        elif tx < 0:
            tx = self.dimY - 1
        if ty >= self.dimX:
            ty = 0
        elif ty < 0:
            ty = self.dimX - 1
        return (tx, ty) in self.walls

    def lbeingMove(self, lbeing_idx, displacement):
        active_lbeing = self.lbeingA if lbeing_idx == 0 else self.lbeingB
        opponent = self.lbeingB if lbeing_idx == 0 else self.lbeingA

        # P3 — I muri bloccano il movimento: se la cella di destinazione
        # (con wrapping toroidale) contiene un muro, il tank resta fermo.
        if self._wall_blocks_move(active_lbeing, displacement):
            return

        active_lbeing.move(displacement, self.dimX, self.dimY)
        
        # Check collisione 'tank-vs-tank' (urto micidiale per entrambi)
        if self.lbeingA.getPos() == self.lbeingB.getPos():
            self.endStage = True
            self.status["A"]["alive"] = False
            self.status["B"]["alive"] = False
            self.status["A"]["hp"] = 0
            self.status["B"]["hp"] = 0
            self.events.append({"type": "crash"})

    def lbeingTurn(self, lbeing_idx, direction):
        target = self.lbeingA if lbeing_idx == 0 else self.lbeingB
        target.turn(direction)

    def fireBullet(self, lbeing_idx):
        if lbeing_idx == 0:
            direction = self.lbeingA.getDirection()
            pos = self.lbeingA.getPos()
            shape = "'"
        else:
            direction = self.lbeingB.getDirection()
            pos = self.lbeingB.getPos()
            shape = "°"
            
        bullet = Bullet(direction=direction, shape=shape, initialX=pos.getX(), initialY=pos.getY())
        bullet.owner = "A" if lbeing_idx == 0 else "B"
        self.bullets.append(bullet)
        self.events.append({"type": "fire", "source": "A" if lbeing_idx == 0 else "B"})
