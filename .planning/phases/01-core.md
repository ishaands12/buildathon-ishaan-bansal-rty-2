# Phase 1 · Core + 2048

Discuss: the engine owns game rules and the harness calls the same five tools for any adapter. Seeded runs use injectable decision policies for repeatable verification. The provider is a separate decision implementation.

Plan: define the game interface, implement the 2048 slide and spawn, expose tools, and run the 200-step loop. Gate tests cover the end of a complete game, invalid moves, and non-mutating simulation.

Verified: three core tests passed. The default seeded 2048 game ended naturally after 123 moves, scored 1036, and reported zero illegal moves. The preview preserved both game state and random state.
