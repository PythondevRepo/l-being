"""
P3 — Test degli ostacoli (muri) nel campo di battaglia.

Coperture:
- generazione del layout (simmetria puntuale, bound, determinismo col seed);
- default disattivato per retrocompatibilità;
- blocco del movimento dei tank (incluso il movimento con wrapping);
- assorbimento dei proiettili sui muri;
- protezione spawn (i tank non nascono su un muro) e stabilità dei muri tra i round;
- esposizione dei muri in get_state().
"""
import pytest
from engine.lbeing_battlefield_web import LBeingBattleFieldWeb, generate_walls
from engine.LBeing import Bullet
from engine.LBeing_utilities import Vect2D


# --- Generazione del layout ------------------------------------------------------------------------

class TestGenerateWalls:

    def test_point_symmetry(self):
        # Ogni muro (x, y) ha il suo specchio (dimY-1-x, dimX-1-y)
        walls = generate_walls(dimX=40, dimY=20, seed=42)
        assert len(walls) > 0
        for x, y in walls:
            assert (20 - 1 - x, 40 - 1 - y) in walls

    def test_within_bounds(self):
        walls = generate_walls(dimX=40, dimY=20, seed=7)
        for x, y in walls:
            assert 0 <= x < 20  # x = riga
            assert 0 <= y < 40  # y = colonna

    def test_deterministic_with_seed(self):
        assert generate_walls(40, 20, seed=123) == generate_walls(40, 20, seed=123)

    def test_different_seeds_differ(self):
        assert generate_walls(40, 20, seed=1) != generate_walls(40, 20, seed=2)


# --- Default retrocompatibile ----------------------------------------------------------------------------

class TestWallsDisabledByDefault:

    def test_no_walls_by_default(self):
        bf = LBeingBattleFieldWeb(dimX=10, dimY=10)
        assert bf.walls == set()
        assert bf.get_state()["walls"] == []


# --- Blocco del movimento --------------------------------------------------------------------------------

class TestMovementBlocking:

    def test_move_into_wall_blocked(self):
        bf = LBeingBattleFieldWeb(dimX=10, dimY=10)
        bf.walls = {(5, 6)}
        bf.lbeingA.setPos(Vect2D(5, 5))
        bf.lbeingA.turn([0, 1])  # est: la colonna cresce
        bf.lbeingMove(0, 1)
        pos = bf.lbeingA.getPos()
        assert (pos.getX(), pos.getY()) == (5, 5)  # il tank resta fermo

    def test_move_free_cell_ok(self):
        bf = LBeingBattleFieldWeb(dimX=10, dimY=10)
        bf.walls = {(5, 6)}
        bf.lbeingA.setPos(Vect2D(5, 5))
        bf.lbeingA.turn([0, -1])  # ovest: cella libera
        bf.lbeingMove(0, 1)
        pos = bf.lbeingA.getPos()
        assert (pos.getX(), pos.getY()) == (5, 4)

    def test_wrap_move_into_wall_blocked(self):
        # dalla riga 0 verso nord (riga -1) il wrap porta alla riga dimY-1:
        # se c'è un muro lì, il movimento deve essere bloccato
        bf = LBeingBattleFieldWeb(dimX=12, dimY=8)
        bf.walls = {(7, 5)}
        bf.lbeingA.setPos(Vect2D(0, 5))
        bf.lbeingA.turn([-1, 0])  # nord: la riga diminuisce
        bf.lbeingMove(0, 1)
        pos = bf.lbeingA.getPos()
        assert (pos.getX(), pos.getY()) == (0, 5)

    def test_large_displacement_wrap_matches_engine(self):
        # disp maggiore del campo: la semantica di __checkBound è correzione
        # singola (non modulo): da riga 7 in sud di 3 passi si arriva a riga 0.
        # Se in quella cella c'è un muro, il movimento è bloccato.
        bf = LBeingBattleFieldWeb(dimX=12, dimY=8)
        bf.walls = {(0, 2)}
        bf.lbeingA.setPos(Vect2D(7, 2))
        bf.lbeingA.turn([1, 0])  # sud: la riga cresce
        bf.lbeingMove(0, 3)
        pos = bf.lbeingA.getPos()
        assert (pos.getX(), pos.getY()) == (7, 2)


# --- Assorbimento dei proiettili --------------------------------------------------------------------------

class TestBulletAbsorption:

    def test_bullet_absorbed_by_wall(self):
        bf = LBeingBattleFieldWeb(dimX=20, dimY=20)
        bf.walls = {(10, 11)}
        bullet = Bullet(direction=[0, 1], shape="'", initialX=10, initialY=10)
        bullet.owner = "A"
        bf.bullets.append(bullet)
        bf.update_logic()
        assert bf.bullets == []  # il proiettile è stato assorbito dal muro
        assert bf.status["B"]["hp"] == 3  # nessun danno

    def test_bullet_passes_free_cell(self):
        # sanity: senza muri il proiettile sopravvive al tick
        bf = LBeingBattleFieldWeb(dimX=20, dimY=20)
        bullet = Bullet(direction=[0, 1], shape="'", initialX=10, initialY=10)
        bullet.owner = "A"
        bf.bullets.append(bullet)
        bf.update_logic()
        assert len(bf.bullets) == 1
        assert (bf.bullets[0].getPos().getX(), bf.bullets[0].getPos().getY()) == (10, 11)


# --- Spawn e stabilità --------------------------------------------------------------------------------------

class TestSpawnProtection:

    def test_spawn_never_on_wall(self):
        # campo tutto muro tranne la riga 5: i tank devono sempre nascere lì
        bf = LBeingBattleFieldWeb(dimX=10, dimY=10)
        bf.walls = {(r, c) for r in range(10) for c in range(10) if r != 5}
        for _ in range(20):
            bf.resetStage()
            for lb in (bf.lbeingA, bf.lbeingB):
                pos = lb.getPos()
                assert not bf.is_wall(pos.getX(), pos.getY())

    def test_walls_stable_across_reset(self):
        bf = LBeingBattleFieldWeb(dimX=20, dimY=20, with_walls=True)
        before = set(bf.walls)
        assert len(before) > 0
        for _ in range(5):
            bf.resetStage()
            assert bf.walls == before

    def test_get_state_exposes_walls(self):
        bf = LBeingBattleFieldWeb(dimX=20, dimY=20, with_walls=True)
        state = bf.get_state()
        walls = state["walls"]
        assert walls == sorted(walls)  # lista ordinata di coppie [x, y]
        assert set(map(tuple, walls)) == bf.walls
        for x, y in walls:
            assert 0 <= x < 20 and 0 <= y < 40
