from .LBeing import LBeing, Bullet, Vect2D
import os

class LBeingBattleFieldWeb(object):
    """
    Versione Web del campo di battaglia.
    Invece di stampare a video, mantiene lo stato e lo restituisce come dizionario JSON-serializzabile.
    """
    def __init__(self, dimX=40, dimY=20, lbeingA=None, lbeingB=None):
        self.dimX = dimX
        self.dimY = dimY
        # self.space non serve più per il rendering testuale, ma lo manteniamo per la logica di collisione
        # che si basa su self.space[x][y]
        self.element = ' '
        self.space = self.createSpace()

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

    def resetStage(self):
        self.lbeingA.reset(self.dimX, self.dimY)
        self.lbeingB.reset(self.dimX, self.dimY)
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

    def lbeingMove(self, lbeing_idx, displacement):
        active_lbeing = self.lbeingA if lbeing_idx == 0 else self.lbeingB
        opponent = self.lbeingB if lbeing_idx == 0 else self.lbeingA
        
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
