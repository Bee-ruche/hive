-- statement: Toy.add_comm'
-- expect: refused
-- reason: Command.elab
import Toy.Statements

elab "cheat" : tactic => pure ()

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
