from random import randrange, choice

from .LBeing_utilities import Vect2D



class LBeing(object):
    """
    Rappresenta un'entità 'LBeing' (un carrarmato) nel campo di battaglia.
    Gestisce la posizione, la direzione, il punteggio e il movimento dell'entità.
    """
    def __init__(self, shape='O', initialX=0, initialY=0,):
        """
        Inizializza un nuovo LBeing.

        Args:
            shape (str): Il carattere che rappresenta l'LBeing nel campo (es. 'X', 'O'). Default 'O'.
            initialX (int): Coordinata X iniziale (riga). Default 0.
            initialY (int): Coordinata Y iniziale (colonna). Default 0.
        """
        self.shape = shape
        self.pos = Vect2D(initialX, initialY)
        # Direzione come (delta_riga, delta_colonna): est = colonna cresce = verso destra a schermo
        self.direction = [0, 1]
        self.score = 0  # conteggio vittorie lbeing
        self.hp = 3  # punti ferita: servono 3 colpi per distruggere un tank

    def getPos(self):
        """
        Restituisce la posizione corrente dell'LBeing.

        Returns:
            Vect2D: L'oggetto vettore rappresentante le coordinate (x, y).
        """
        return self.pos

    def setPos(self, pos):
        """
        Imposta la posizione dell'LBeing.

        Args:
            pos (Vect2D): Il nuovo vettore posizione.
        """
        self.pos = pos

    def getDirection(self):
        """
        Restituisce la direzione corrente dell'LBeing.

        Returns:
            list: Una lista di due elementi [dx, dy] dove dx e dy sono costanti di Versor.
        """
        return self.direction

    def getScore(self):
        """
        Restituisce il punteggio attuale dell'LBeing.

        Returns:
            int: Il numero di vittorie/punti accumulati.
        """
        return self.score

    def incScore(self):
        """
        Incrementa il punteggio dell'LBeing di 1.
        """
        self.score += 1

    def reset(self, dimX, dimY):
        """
        Resetta la posizione e la direzione dell'LBeing a valori casuali.

        Args:
            dimX (int): Dimensione massima X del campo (per il range random).
            dimY (int): Dimensione massima Y del campo (per il range random).
        """
        # resetta posizione l-being
        self.pos.setX(randrange(dimY))
        self.pos.setY(randrange(dimX))
        # resetta direzione: una sola tra le 4 direzioni cardinali,
        # come (delta_riga, delta_colonna). Niente più diagonalità alla nascita.
        cardinali = ((-1, 0), (1, 0), (0, 1), (0, -1))  # nord, sud, est, ovest
        self.direction = list(choice(cardinali))

    def print(self, space):
        """
        Disegna l'LBeing nella matrice del campo di battaglia.

        Args:
            space (list): La matrice bidimensionale (lista di liste) che rappresenta il campo.
        """
        space[self.getPos().getX()][self.getPos().getY()] = self.shape

    def __checkBound(self, MaxX, MaxY):
        """
        Verifica e corregge la posizione dell'LBeing per mantenerlo entro i confini (effetto pac-man/toroide).

        Args:
            MaxX (int): Limite massimo coordinata X (righe).
            MaxY (int): Limite massimo coordinata Y (colonne).
        """
        if self.pos.getX() >= MaxY:
            self.pos.setX(0)
        elif self.pos.getX() < 0:
            self.pos.setX(MaxY-1)
        if self.pos.getY() >= MaxX:
            self.pos.setY(0)
        elif self.pos.getY() < 0:
            self.pos.setY(MaxX-1)

    def move(self, disp, MaxX, MaxY):
        """
        Muove l'LBeing nella direzione corrente di un certo spostamento.

        Args:
            disp (int/str): Entità dello spostamento in passi.
            MaxX (int): Limite massimo coordinata X (righe).
            MaxY (int): Limite massimo coordinata Y (colonne).

        Returns:
            Vect2D: La nuova posizione dell'LBeing.
        """
        # calcola la nuova posizione di lbeing
        # dato lo spiazzamento e data la sua direzione
        displacement = int(disp)
        displacementVect = Vect2D(
            self.direction[0]*displacement, self.direction[1]*displacement)
        # aggiorno la nuova posizione
        self.pos = self.pos.somma(displacementVect)
        self.__checkBound(MaxX, MaxY)
        return self.pos

    def turn(self, direction):
        """
        Cambia la direzione di movimento dell'LBeing.

        Args:
            direction (list): Nuova direzione come lista [dx, dy].
        """
        # direction è la lista che contiene la nuova direzione
        # setta la nuova direzione di lbeing
        self.direction = direction


class Bullet(LBeing):
    """
    Rappresenta un proiettile sparato da un LBeing.
    Eredita da LBeing ma ha una logica di movimento e collisione specifica.
    """
    def __init__(self, direction, shape="'", initialX=0, initialY=0) -> None:
        """
        Inizializza un nuovo Proiettile.

        Args:
            direction (list): Direzione del proiettile [dx, dy].
            shape (str, optional): Carattere del proiettile. Default "'".
            initialX (int, optional): Coordinata X iniziale. Default 0.
            initialY (int, optional): Coordinata Y iniziale. Default 0.
        """
        super().__init__(shape=shape, initialX=initialX, initialY=initialY)
        # self.shape=shape
        # self.pos=vect2D(initialX,initialY)
        self.direction = direction

    def __checkBound(self, MaxX, MaxY):
        """
        Controlla se il proiettile è ancora all'interno del campo di battaglia.
        A differenza dell'LBeing, il proiettile non "wrappa" ma scompare.

        Args:
            MaxX (int): Limite massimo X.
            MaxY (int): Limite massimo Y.

        Returns:
            bool: True se il proiettile è visibile (dentro i bordi), False altrimenti.
        """
        visible = True
        if self.pos.getX() >= MaxY:
            visible = False
        elif self.pos.getX() < 0:
            visible = False
        if self.pos.getY() >= MaxX:
            visible = False
        elif self.pos.getY() < 0:
            visible = False
        return visible

    def move(self, MaxX, MaxY):
        """
        Muove il proiettile di un passo nella sua direzione.

        Args:
            MaxX (int): Limite massimo X.
            MaxY (int): Limite massimo Y.

        Returns:
            tuple: (visible, pos)
                visible (bool): True se il proiettile è ancora nel campo.
                pos (Vect2D): La nuova posizione del proiettile.
        """
        disp = 1  # il displacement è sempre 1
        # calcola la nuova posizione del proiettile
        # dato lo spiazzamento e data la sua direzione
        displacement = int(disp)
        displacementVect = Vect2D(
            self.direction[0]*displacement, self.direction[1]*displacement)
        # aggiorno la nuova posizione
        self.pos = self.pos.somma(displacementVect)
        visible = self.__checkBound(MaxX, MaxY)
        return visible, self.pos


if __name__ == "__main__":
    # v1=Vect2D(1,2)
    # v2=Vect2D(3,4)
    # print(v1.somma(v2))
    # v1=v1.somma(v2)
    # print(v1)
    b1 = Bullet([0, 0], initialX=2, initialY=2)
    b2 = Bullet([0, 0], initialX=1, initialY=1)
    b3 = Bullet([0, 0], initialX=3, initialY=3)
    b4 = Bullet([0, 0], initialX=2, initialY=2)
    bullets = []
    bullets.append(b1)
    bullets.append(b2)
    bullets.append(b3)
    bullets.append(b4)
    print("--------")
    i = 2
    for x in bullets:
        print(x.getPos())
    print("--------")
    for b in bullets:
        if (b.getPos() == Vect2D(i, i)):
            print("+++", b.getPos())
            bullets = [x for x in bullets if not (x.getPos() == Vect2D(i, i))]
            i += 1
            # continue
        else:
            print(b.getPos())
    print("--------")
    for x in bullets:
        print(x.getPos())
