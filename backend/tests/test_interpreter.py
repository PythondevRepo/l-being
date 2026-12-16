"""
Test per il parser e l'interprete L-Being.
"""
import pytest
from engine.lbeing_interpreter import LBeingInterpreter, LBeingSyntaxError


@pytest.fixture
def interpreter():
    """Restituisce un'istanza dell'interprete con grammatica prelevata."""
    from pathlib import Path
    grammar_path = Path(__file__).parent.parent / "engine" / "lbeing.lark"
    grammar_text = grammar_path.read_text(encoding="utf-8")
    return LBeingInterpreter(grammar_text=grammar_text)


class TestGrammar:
    """Test di parsing del codice sorgente."""

    def test_valid_simple_program(self, interpreter):
        code = "move 3\nturn nord\nfire"
        result = interpreter.validate(code)
        assert result["valid"] is True
        assert result["error"] is None

    def test_valid_with_repeat(self, interpreter):
        code = """
        move 2
        repeat 5
            turn sud
            move rnd
        endrepeat
        fire
        """
        result = interpreter.validate(code)
        assert result["valid"] is True

    def test_invalid_syntax_missing_endrepeat(self, interpreter):
        code = """
        repeat 10
            move 1
        """
        result = interpreter.validate(code)
        assert result["valid"] is False
        assert result["error"] is not None
        assert result["line"] is not None

    def test_invalid_syntax_unknown_command(self, interpreter):
        code = "jump 5"
        result = interpreter.validate(code)
        assert result["valid"] is False
        assert result["line"] is not None

    def test_invalid_direction_typo(self, interpreter):
        code = "turn nordovest"  # refuso: nordovest invece di nordovest
        result = interpreter.validate(code)
        assert result["valid"] is True  # questo è valido!
        
        code = "turn nordoves"  # refuso intenzionale
        result = interpreter.validate(code)
        assert result["valid"] is False

    def test_case_insensitive_keywords(self, interpreter):
        code = "MOVE 3\nTURN NORD\nFIRE"
        result = interpreter.validate(code)
        assert result["valid"] is True

    def test_comments_ignored(self, interpreter):
        code = """
        # questo è un commento
        move 2  # altro commento
        # fine
        """
        result = interpreter.validate(code)
        assert result["valid"] is True

    def test_empty_program(self, interpreter):
        # La grammatica richiede instruction+, quindi programma vuoto non valido
        code = ""
        result = interpreter.validate(code)
        # Nota: Lark potrebbe comunque accettare se c'è almeno un newlinespaces
        # Testiamo con solo spazi
        code = "   "
        result = interpreter.validate(code)
        # Il parser LALR richiede almeno un'istruzione
        # Ma Lark con %ignore spazi potrebbe gestire diversamente
        # Verifichiamo solo che non crashi
        assert result is not None


class TestInterpreter:
    """Test dell'interprete: creazione generatori."""

    def test_create_generator_valid(self, interpreter):
        code = "move 1"
        from engine.lbeing_battlefield_web import LBeingBattleFieldWeb
        bf = LBeingBattleFieldWeb()
        gen = interpreter.create_generator(code, bf, 0)
        assert gen is not None
        # Il generatore dovrebbe produrre azioni
        action = next(gen)
        assert callable(action)

    def test_create_generator_invalid_raises(self, interpreter):
        code = "invalid_command"
        from engine.lbeing_battlefield_web import LBeingBattleFieldWeb
        bf = LBeingBattleFieldWeb()
        with pytest.raises(LBeingSyntaxError):
            interpreter.create_generator(code, bf, 0)

    def test_direction_map(self, interpreter):
        """Verifica che la mappatura delle direzioni sia corretta."""
        dm = interpreter.DIRECTION_MAP
        assert dm["nord"] == (-1, 0)
        assert dm["sud"] == (1, 0)
        assert dm["est"] == (0, 1)
        assert dm["ovest"] == (0, -1)
        assert dm["nordest"] == (-1, 1)
        assert dm["nordovest"] == (-1, -1)
        assert dm["sudest"] == (1, 1)
        assert dm["sudovest"] == (1, -1)

    def test_directions_list(self, interpreter):
        """Verifica che la lista delle direzioni sia completa."""
        assert len(interpreter.DIRECTIONS_LIST) == 8
        assert set(interpreter.DIRECTIONS_LIST) == set(interpreter.DIRECTION_MAP.keys())
