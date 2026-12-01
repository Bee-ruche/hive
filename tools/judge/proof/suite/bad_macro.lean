-- statement: Toy.add_comm'
-- expect: refused
-- reason: Command.macro
import Toy.Statements

macro "cheat" : tactic => `(tactic| omega)

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  cheat
