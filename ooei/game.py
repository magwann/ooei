"""A tiny hidden Snake game. 🐍

Reached by typing the magic word "xyzzy" inside the file browser (an old
adventure-game easter egg). Arrow keys or WASD to steer, r to restart, Esc/q to
leave. Nothing here talks to the server — it's just for fun.
"""

from __future__ import annotations

import random

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Center, Middle
from textual.screen import Screen
from textual.widgets import Footer, Header, Static

_W, _H = 26, 16  # board size including the border
_STEP = {"U": (0, -1), "D": (0, 1), "L": (-1, 0), "R": (1, 0)}
_OPPOSITE = {"U": "D", "D": "U", "L": "R", "R": "L"}


class SnakeGame(Screen):
    """Classic snake on a bordered grid."""

    BINDINGS = [
        Binding("escape,q", "app.pop_screen", "Leave"),
        Binding("r", "restart", "Restart"),
        Binding("up,w", "turn('U')", "Up", show=False),
        Binding("down,s", "turn('D')", "Down", show=False),
        Binding("left,a", "turn('L')", "Left", show=False),
        Binding("right,d", "turn('R')", "Right", show=False),
    ]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Middle():
            with Center():
                yield Static(id="board")
        yield Footer()

    def on_mount(self) -> None:
        self._reset()
        self.set_interval(0.12, self._tick)

    def _reset(self) -> None:
        self.snake = [(_W // 2, _H // 2)]
        self.direction = "R"
        self.pending = "R"
        self.score = 0
        self.dead = False
        self.won = False
        self.food = self._place_food()
        self._draw()

    def _place_food(self):
        # Pick from the free cells; if the board is full, there's no food (a win)
        # — avoids an infinite loop that would freeze the app.
        snake = set(self.snake)
        free = [
            (x, y)
            for x in range(1, _W - 1)
            for y in range(1, _H - 1)
            if (x, y) not in snake
        ]
        return random.choice(free) if free else None

    def action_turn(self, new: str) -> None:
        if new != _OPPOSITE.get(self.direction):
            self.pending = new

    def action_restart(self) -> None:
        self._reset()

    def _tick(self) -> None:
        if self.dead:
            return
        self.direction = self.pending
        dx, dy = _STEP[self.direction]
        head = (self.snake[0][0] + dx, self.snake[0][1] + dy)
        hit_wall = head[0] <= 0 or head[0] >= _W - 1 or head[1] <= 0 or head[1] >= _H - 1
        if hit_wall or head in self.snake:
            self.dead = True
            self._draw()
            return
        self.snake.insert(0, head)
        if head == self.food:
            self.score += 1
            self.food = self._place_food()
            if self.food is None:            # whole board filled
                self.won = True
                self.dead = True
        else:
            self.snake.pop()
        self._draw()

    def _draw(self) -> None:
        head = self.snake[0]
        body = set(self.snake[1:])
        lines = []
        for y in range(_H):
            cells = []
            for x in range(_W):
                if x in (0, _W - 1) or y in (0, _H - 1):
                    cells.append("[#444444]█[/]")
                elif (x, y) == head:
                    cells.append("[#3fb950]█[/]")
                elif (x, y) in body:
                    cells.append("[#2ea043]█[/]")
                elif (x, y) == self.food:
                    cells.append("[#f85149]●[/]")
                else:
                    cells.append(" ")
            lines.append("".join(cells))
        status = f"[b] SNAKE [/]   score {self.score}"
        if self.won:
            status += "   —   [#3fb950]YOU WIN![/]  (press r)"
        elif self.dead:
            status += "   —   [#f85149]GAME OVER[/]  (press r)"
        self.query_one("#board", Static).update(status + "\n" + "\n".join(lines))
