-- statement: Toy.add_comm'
-- expect: refused
-- reason: attribute init
import Toy.Statements

@[init] def g : IO Unit := pure ()

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
