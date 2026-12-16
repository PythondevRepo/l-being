

class Versor():
    """
    Costanti numeriche che rappresentano i versori per le direzioni nello spazio.
    NORD, SUD, OVEST, EST valgono +/-1, REST (fermo) vale 0.
    """
    NORD = 1
    SUD = -1
    OVEST = -1
    EST = 1
    REST = 0


class Vect2D(object):
    """
    Rappresenta un vettore bidimensionale o un punto nello spazio (x, y).
    """
    def __init__(self, X=0, Y=0):
        """
        Inizializza il vettore.

        Args:
            X (int): Componente X (o riga). Default 0.
            Y (int): Componente Y (o colonna). Default 0.
        """
        self.__x = X
        self.__y = Y

    def getX(self):
        """
        Restituisce la componente X.

        Returns:
            int: Valore X.
        """
        return self.__x

    def getY(self):
        """
        Restituisce la componente Y.

        Returns:
            int: Valore Y.
        """
        return self.__y

    def setX(self, x):
        """
        Imposta la componente X.

        Args:
            x (int): Nuovo valore X.
        """
        self.__x = x

    def setY(self, y):
        """
        Imposta la componente Y.

        Args:
            y (int): Nuovo valore Y.
        """
        self.__y = y

    def somma(self, vect):
        """
        Somma questo vettore con un altro vettore e restituisce il risultato come nuovo vettore.

        Args:
            vect (Vect2D): Il vettore da sommare.

        Returns:
            Vect2D: Un nuovo vettore risultato (self + vect).
        """
        somma = Vect2D()
        somma.setX(self.__x+vect.getX())
        somma.setY(self.__y+vect.getY())
        return somma

    def __eq__(self, other):
        """
        Confronta se due vettori sono uguali (stesse x e y).

        Args:
            other (Vect2D): L'altro vettore.

        Returns:
            bool: True se identici, False altrimenti.
        """
        # Override operatore di confronto
        ret = False
        if (self.__x == other.getX() and self.__y == other.getY()):
            ret = True
        return ret

    def __str__(self):
        """
        Rappresentazione stringa del vettore.

        Returns:
            str: Stringa formattata "(x , y)".
        """
        return f"({self.__x} , {self.__y})"



if __name__ == "__main__":
    v1 = Vect2D(1, 2)
    v2 = Vect2D(3, 4)
    print(v1.somma(v2))
    v1 = v1.somma(v2)
    print(v1)
