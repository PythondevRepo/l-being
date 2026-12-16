from lark import Lark
from lark.exceptions import LarkError
from lark.visitors import Interpreter
from random import choice
from pathlib import Path
from collections import OrderedDict
import logging

logger = logging.getLogger("lbeing.interpreter")


class LBeingSyntaxError(Exception):
    """
    Errore di sintassi del programma L-Being, con posizione (riga/colonna).
    Pensato per essere mostrato allo studente in modo chiaro e azionabile.
    """
    def __init__(self, message, line=None, column=None):
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column


def _lark_detail_it(e):
    """
    Traduce il dettaglio tecnico di un'eccezione Lark in italiano,
    adattandosi al tipo di errore. Fallback: prima riga del messaggio Lark.
    """
    name = type(e).__name__
    if name == "UnexpectedToken":
        token = getattr(e, "token", None)
        ttype = getattr(token, "type", None)
        text = getattr(token, "value", None)
        if ttype == "$END" or not text:
            # Il parser ha raggiunto la fine del programma inattesa:
            # quasi sempre manca un endrepeat (o c'è un repeat di troppo).
            return "fine del programma inattesa (manca un endrepeat?)"
        return f"comando o parola non riconosciuta: «{text}»"
    if name == "UnexpectedCharacters":
        char = getattr(e, "char", None)
        if char:
            return f"carattere non valido nel programma: «{char}»"
        return "carattere non valido nel programma"
    if name in ("UnexpectedEOF", "UnexpectedStream"):
        return "fine del programma inattesa (manca un endrepeat?)"
    return str(e).splitlines()[0].strip()


def format_lark_error(e):
    """
    Converte un'eccezione di Lark in una LBeingSyntaxError con messaggio in italiano.
    Estrapola riga/colonna dagli attributi .line/.column delle eccezioni Lark
    (UnexpectedToken, UnexpectedCharacters, UnexpectedEOF, ...).
    """
    line = getattr(e, "line", None)
    column = getattr(e, "column", None)
    detail = _lark_detail_it(e)
    if line is not None and column is not None:
        where = f" alla riga {line}, colonna {column}"
    elif line is not None:
        where = f" alla riga {line}"
    else:
        where = ""
    return LBeingSyntaxError(f"Errore di sintassi{where}: {detail}", line, column)


class LBeingInterpreter(Interpreter):
    """
    Interprete del linguaggio L-Being basato su Lark.
    Implementa il pattern Visitor per navigare l'Abstract Syntax Tree (AST) generato dalla grammatica
    e trasformare le istruzioni in azioni sul campo di battaglia.
    """
    # Convenzione: ogni direzione è una tupla (delta_riga, delta_colonna).
    # 'nord' decrementa la riga => il tank si muove verso l'ALTO a schermo.
    # 'est' incrementa la colonna => il tank si muove verso DESTRA a schermo.
    DIRECTION_MAP = {
        "nord": (-1, 0),
        "sud": (1, 0),
        "est": (0, 1),
        "ovest": (0, -1),
        "nordest": (-1, 1),
        "nordovest": (-1, -1),
        "sudest": (1, 1),
        "sudovest": (1, -1),
    }

    DIRECTIONS_LIST = ["nord", "sud", "est", "ovest", "nordest", "nordovest", "sudest", "sudovest"]

    # Limite di sicurezza su `repeat N`: impedisce che un singolo loop
    # espanda il programma oltre 10.000 iterazioni (protezione da
    # "repeat 999999999" scritto dagli studenti). Valore di classe così
    # che l'insegnante possa alzarlo in un eventuale override.
    MAX_REPEAT_STEPS = 10_000

    # Cache LRU dell'AST indicizzato per testo del programma: in aula lo
    # stesso programma viene riavviato decine di volte, evita di rifare
    # il parsing LALR a ogni avvio. Dimensione limitata per non crescere
    # all'infinito tra una sessione e l'altra.
    AST_CACHE_MAX = 64

    def __init__(self, grammar_text=None):
        """
        Inizializza l'interprete e il parser Lark.

        Args:
            grammar_text (str, optional): Testo della grammatica EBNF. Se None, carica da 'lbeing.lark'.
        """
        # Carichiamo la grammatica
        if grammar_text:
             self.grammar = grammar_text
        else:
            default_grammar = Path(__file__).resolve().parent / "lbeing.lark"
            with open(default_grammar, "r", encoding="utf-8") as f:
                self.grammar = f.read()
        self.parser = Lark(self.grammar, start='start', parser='lalr')
        self._ast_cache = OrderedDict()
        # Riga sorgente (1-based) dell'istruzione in esecuzione per ogni LBeing,
        # aggiornata durante la generazione pigra delle azioni (modalità spia/theater).
        # Chiave: lbeing_idx (0 o 1).
        self.current_line = {}

    def parse(self, program_text):
        """
        Parsa il programma in modo EAGER (immediato): gli errori di sintassi
        vengono sollevati subito, non al primo passo della simulazione.

        Raises:
            LBeingSyntaxError: se il programma non è valido (con riga/colonna).
        """
        try:
            return self.parser.parse(program_text)
        except LarkError as e:
            raise format_lark_error(e) from e

    def _parse_cached(self, program_text):
        """
        Parsing con cache LRU: lo stesso testo di programma (caso tipico in
        aula, dove si preme "Avvia" decine di volte) non viene riscritto
        dall'interprete LALR a ogni avvio.
        """
        if program_text in self._ast_cache:
            self._ast_cache.move_to_end(program_text)
            return self._ast_cache[program_text]
        tree = self.parse(program_text)
        self._ast_cache[program_text] = tree
        if len(self._ast_cache) > self.AST_CACHE_MAX:
            self._ast_cache.popitem(last=False)
        return tree

    def _capped_repeat_count(self, count):
        """
        Applica il limite di sicurezza a un `repeat N`: valori eccessivi
        (es. "repeat 999999999") vengono ridotti a MAX_REPEAT_STEPS.
        """
        if count > self.MAX_REPEAT_STEPS:
            logger.warning("repeat limit: %d iterazioni richieste, limitato a %d",
                           count, self.MAX_REPEAT_STEPS)
            return self.MAX_REPEAT_STEPS
        return count

    def validate(self, program_text):
        """
        Validazione senza esecuzione (usata dall'endpoint POST /validate).

        Returns:
            dict: {"valid": bool, "error": str|None, "line": int|None, "column": int|None}
        """
        try:
            self._parse_cached(program_text)
            return {"valid": True, "error": None, "line": None, "column": None}
        except LBeingSyntaxError as e:
            # parse() converge già gli errori Lark in LBeingSyntaxError
            # (con messaggio in italiano e riga/colonna): li passiamo così.
            return {"valid": False, "error": e.message, "line": e.line, "column": e.column}

    def create_generator(self, program_text, battlefield, lbeing_idx):
        """
        Valida EAGER il programma e restituisce un generatore di azioni.
        Solleva LBeingSyntaxError subito se il codice non è valido, così
        l'errore viene mostrato allo studente prima che la partita parta.

        Args:
            program_text (str): Il codice sorgente del programma l-being.
            battlefield (LBeingBattleField): Istanza del campo di battaglia su cui agire.
            lbeing_idx (int): Indice dell'LBeing (0 o 1) controllato da questo programma.

        Returns:
            generator: un generatore che produce azioni da eseguire, una per passo.
        """
        tree = self._parse_cached(program_text)
        self.current_line[lbeing_idx] = None  # reset all'inizio di ogni nuova partita
        return self._run_program(tree, battlefield, lbeing_idx)

    def _note_line(self, tree, lbeing_idx):
        """
        Registra la riga sorgente dell'istruzione appena visitata (P2 theater).
        Ogni albero di comando ha la keyword Token come primo figlio: da lì
        estrapoliamo .line (1-based, come la vedrà l'editor del frontend).
        """
        if tree.children:
            line = getattr(tree.children[0], "line", None)
            if line is not None:
                self.current_line[lbeing_idx] = line

    def _run_program(self, tree, battlefield, lbeing_idx):
        """Loop infinito del programma (come da specifica originale)"""
        while True:
            yield from self._visit_generator(tree, battlefield, lbeing_idx)

    def _visit_generator(self, tree, battlefield, lbeing_idx):
        """
        Funzione helper ricorsiva per visitare l'albero e generare le azioni.

        Args:
             tree (Tree/Token): Nodo corrente dell'AST.
             battlefield (LBeingBattleField): Campo di battaglia.
             lbeing_idx (int): Indice dell'LBeing.

        Yields:
             callable: Funzione azione da eseguire.
        """
        if tree.data == 'start':
            for child in tree.children:
                yield from self._visit_generator(child, battlefield, lbeing_idx)
                
        elif tree.data == 'instruction':
            yield from self._visit_generator(tree.children[0], battlefield, lbeing_idx)
            
        elif tree.data == 'move_cmd':
            # children = [Token(MOVE_KW), Token(NUMBER | RND)]
            self._note_line(tree, lbeing_idx)
            arg_token = tree.children[1]
            arg = arg_token.value
            if arg.lower() == "rnd":
                def action_rnd():
                    # Move RND logic: Turn random + Move 1
                    random_dir_name = choice(self.DIRECTIONS_LIST)
                    direction = self.DIRECTION_MAP[random_dir_name]
                    battlefield.lbeingTurn(lbeing_idx, direction)
                    battlefield.lbeingMove(lbeing_idx, "1")
                yield action_rnd
            else:
                steps = int(arg)
                def action_move():
                    battlefield.lbeingMove(lbeing_idx, "1")
                
                # Yield N single steps
                for _ in range(steps):
                    yield action_move

        elif tree.data == 'turn_cmd':
            # children = [Token(TURN_KW), Tree(direction) | Token(RND)]
            self._note_line(tree, lbeing_idx)
            node = tree.children[1]
            
            # Check if it's RND token
            if hasattr(node, 'type') and node.type == 'RND':
                 def action_turn_rnd():
                     random_dir_name = choice(self.DIRECTIONS_LIST)
                     direction = self.DIRECTION_MAP[random_dir_name]
                     battlefield.lbeingTurn(lbeing_idx, direction)
                 yield action_turn_rnd
            else:
                 # It's a direction tree
                 dir_name = node.children[0].value.lower()
                 direction = self.DIRECTION_MAP.get(dir_name)
                 
                 def action_turn():
                     if direction:
                         battlefield.lbeingTurn(lbeing_idx, direction)
                 yield action_turn

        elif tree.data == 'fire_cmd':
            # children = [Token(FIRE_KW)]: la keyword dà la posizione della riga
            self._note_line(tree, lbeing_idx)
            def action_fire():
                battlefield.fireBullet(lbeing_idx)
            yield action_fire

        elif tree.data == 'repeat_loop':
            # children = [Token(REPEAT_KW), Token(NUMBER), instruction+, Token(ENDREPEAT_KW)]
            self._note_line(tree, lbeing_idx)
            count_token = tree.children[1]
            count = self._capped_repeat_count(int(count_token.value))
            instructions = tree.children[2:-1]
            
            for _ in range(count):
                for instr in instructions:
                    yield from self._visit_generator(instr, battlefield, lbeing_idx)
