"""
Test per il campo di battaglia L-Being.
"""
import pytest
from engine.lbeing_battlefield_web import LBeingBattleFieldWeb
from engine.LBeing import LBeing, Bullet
from engine.LBeing_utilities import Vect2D


class TestBattleFieldInit:
    """Test di inizializzazione del campo di battaglia."""

    def test_default_dimensions(self):
        bf = LBeingBattleFieldWeb()
        state = bf.get_state()
        assert state["cols"] == 40
        assert state["rows"] == 20

    def test_custom_dimensions(self):
        bf = LBeingBattleFieldWeb(dimX=10, dimY=8)
        state = bf.get_state()
        assert state["cols"] == 10
        assert state["rows"] == 8

    def test_initial_lbeings(self):
        bf = LBeingBattleFieldWeb()
        state = bf.get_state()
        assert "lbeingA" in state
        assert "lbeingB" in state
        assert state["lbeingA"]["alive"] is True
        assert state["lbeingB"]["alive"] is True
        assert state["lbeingA"]["hp"] == 3
        assert state["lbeingB"]["hp"] == 3
        assert state["lbeingA"]["maxHp"] == 3
        assert state["lbeingB"]["maxHp"] == 3


class TestBattleFieldMovement:
    """Test di movimento dei LBeings."""

    def test_move_nord(self):
        bf = LBeingBattleFieldWeb()
        bf.lbeingA.setPos(Vect2D(10, 10))
        bf.lbeingTurn(0, (-1, 0))  # nord
        bf.lbeingMove(0, "1")
        assert bf.lbeingA.getPos().getX() == 9
        assert bf.lbeingA.getPos().getY() == 10

    def test_move_sud(self):
        bf = LBeingBattleFieldWeb()
        bf.lbeingA.setPos(Vect2D(10, 10))
        bf.lbeingTurn(0, (1, 0))  # sud
        bf.lbeingMove(0, "1")
        assert bf.lbeingA.getPos().getX() == 11
        assert bf.lbeingA.getPos().getY() == 10

    def test_move_est(self):
        bf = LBeingBattleFieldWeb()
        bf.lbeingA.setPos(Vect2D(10, 10))
        bf.lbeingTurn(0, (0, 1))  # est
        bf.lbeingMove(0, "1")
        assert bf.lbeingA.getPos().getX() == 10
        assert bf.lbeingA.getPos().getY() == 11

    def test_move_ovest(self):
        bf = LBeingBattleFieldWeb()
        bf.lbeingA.setPos(Vect2D(10, 10))
        bf.lbeingTurn(0, (0, -1))  # ovest
        bf.lbeingMove(0, "1")
        assert bf.lbeingA.getPos().getX() == 10
        assert bf.lbeingA.getPos().getY() == 9

    def test_move_multiple_steps(self):
        bf = LBeingBattleFieldWeb()
        bf.lbeingA.setPos(Vect2D(10, 10))
        bf.lbeingTurn(0, (1, 0))  # sud
        bf.lbeingMove(0, "5")
        assert bf.lbeingA.getPos().getX() == 15
        assert bf.lbeingA.getPos().getY() == 10


class TestBattleFieldWrapping:
    """Test del wrapping toroidale (pac-man)."""

    def test_wrap_nord(self):
        bf = LBeingBattleFieldWeb(dimX=40, dimY=20)
        bf.lbeingA.setPos(Vect2D(0, 10))
        bf.lbeingTurn(0, (-1, 0))  # nord
        bf.lbeingMove(0, "1")
        # Deve wrapare sulla riga massima
        assert bf.lbeingA.getPos().getX() == 19  # dimY-1
        assert bf.lbeingA.getPos().getY() == 10

    def test_wrap_sud(self):
        bf = LBeingBattleFieldWeb(dimX=40, dimY=20)
        bf.lbeingA.setPos(Vect2D(19, 10))
        bf.lbeingTurn(0, (1, 0))  # sud
        bf.lbeingMove(0, "1")
        # Deve wrapare sulla riga 0
        assert bf.lbeingA.getPos().getX() == 0
        assert bf.lbeingA.getPos().getY() == 10

    def test_wrap_est(self):
        bf = LBeingBattleFieldWeb(dimX=40, dimY=20)
        bf.lbeingA.setPos(Vect2D(10, 39))
        bf.lbeingTurn(0, (0, 1))  # est
        bf.lbeingMove(0, "1")
        # Deve wrapare sulla colonna 0
        assert bf.lbeingA.getPos().getX() == 10
        assert bf.lbeingA.getPos().getY() == 0

    def test_wrap_ovest(self):
        bf = LBeingBattleFieldWeb(dimX=40, dimY=20)
        bf.lbeingA.setPos(Vect2D(10, 0))
        bf.lbeingTurn(0, (0, -1))  # ovest
        bf.lbeingMove(0, "1")
        # Deve wrapare sulla colonna massima
        assert bf.lbeingA.getPos().getX() == 10
        assert bf.lbeingA.getPos().getY() == 39


class TestBattleFieldBullets:
    """Test di sparo e collisioni proiettili."""

    def test_fire_bullet(self):
        bf = LBeingBattleFieldWeb()
        bf.lbeingA.setPos(Vect2D(10, 10))
        bf.lbeingTurn(0, (0, 1))  # est
        bf.fireBullet(0)
        assert len(bf.bullets) == 1
        # Le direzioni sono tuple (delta_riga, delta_col)
        assert bf.bullets[0].direction == (0, 1)
        assert bf.bullets[0].owner == "A"

    def test_bullet_moves(self):
        bf = LBeingBattleFieldWeb()
        bf.lbeingA.setPos(Vect2D(10, 10))
        bf.lbeingTurn(0, (0, 1))  # est
        bf.fireBullet(0)
        # Il proiettile dovrebbe muoversi
        initial_y = bf.bullets[0].getPos().getY()
        bf.update_logic()
        assert bf.bullets[0].getPos().getY() == initial_y + 1

    def test_bullet_disappears_out_of_bounds(self):
        bf = LBeingBattleFieldWeb(dimX=10, dimY=8)
        bf.lbeingA.setPos(Vect2D(4, 7))
        # B lontano dalla traiettoria (riga 4): il proiettile deve
        # sparire per bordo campo, non per collisione (test deterministico)
        bf.lbeingB.setPos(Vect2D(0, 0))
        bf.lbeingTurn(0, (0, 1))  # est verso il bordo
        bf.fireBullet(0)
        assert len(bf.bullets) == 1
        # Colonne valide: 0..dimX-1 = 0..9. Il proiettile parte da colonna 7:
        # tick 1 -> colonna 8, tick 2 -> colonna 9, tick 3 -> colonna 10 (fuori)
        bf.update_logic()
        bf.update_logic()
        bf.update_logic()
        assert len(bf.bullets) == 0

    def test_bullet_hits_target(self):
        bf = LBeingBattleFieldWeb()
        bf.lbeingA.setPos(Vect2D(10, 10))
        bf.lbeingB.setPos(Vect2D(10, 12))
        bf.lbeingTurn(0, (0, 1))  # est
        bf.fireBullet(0)
        # Il proiettile dovrebbe colpirlB dopo 2 step
        bf.update_logic()  # bullet a (10, 11)
        bf.update_logic()  # bullet a (10, 12) -> hit!
        # HP di B dovrebbe essere ridotto
        assert bf.status["B"]["hp"] == 2
        assert not bf.endStage

    def test_bullet_destroys_target(self):
        bf = LBeingBattleFieldWeb()
        bf.lbeingA.setPos(Vect2D(10, 10))
        bf.lbeingB.setPos(Vect2D(10, 13))
        bf.lbeingTurn(0, (0, 1))  # est
        # Semantica: ogni proiettile causa 1 danno poi viene rimosso.
        # B ha 3 HP: servono 3 colpi distinti per distruggerlo.
        # Sparando 3 proiettili insieme viaggiano in parallelo e colpiscono
        # tutti sulla stessa cella (stesso owner => nessun clash).
        bf.fireBullet(0)
        bf.fireBullet(0)
        bf.fireBullet(0)
        assert len(bf.bullets) == 3
        # Tick 1: colonna 11, tick 2: colonna 12, tick 3: colonna 13 -> 3 hit
        bf.update_logic()
        bf.update_logic()
        bf.update_logic()
        assert bf.status["B"]["hp"] == 0
        assert bf.status["B"]["alive"] is False
        assert bf.endStage
        assert bf.lbeingA.score == 1
        assert len(bf.bullets) == 0
        types = [e["type"] for e in bf.events]
        assert types.count("hit") == 2  # hp 3->2 e 2->1
        assert "destroyed" in types

    def test_bullet_clash(self):
        bf = LBeingBattleFieldWeb()
        bf.lbeingA.setPos(Vect2D(10, 10))
        bf.lbeingB.setPos(Vect2D(10, 14))
        bf.lbeingTurn(0, (0, 1))  # est
        bf.lbeingTurn(1, (0, -1))  # ovest
        bf.fireBullet(0)
        bf.fireBullet(1)
        # I proiettili si incontrano a metà strada
        bf.update_logic()
        bf.update_logic()
        bf.update_logic()
        # Dovrebbe esserci stato un clash
        events = [e for e in bf.events if e["type"] == "bullet_clash"]
        assert len(events) > 0


class TestBattleFieldCollision:
    """Test di collisione tank-vs-tank."""

    def test_tank_crash(self):
        bf = LBeingBattleFieldWeb()
        bf.lbeingA.setPos(Vect2D(10, 10))
        bf.lbeingB.setPos(Vect2D(10, 11))
        bf.lbeingTurn(0, (0, 1))  # est
        bf.lbeingMove(0, "1")
        # Ora A è in (10, 11), dove c'è B
        # Dovrebbe esserci una collisione
        assert bf.endStage
        assert bf.status["A"]["alive"] is False
        assert bf.status["B"]["alive"] is False
