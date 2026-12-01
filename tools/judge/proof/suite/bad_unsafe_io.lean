-- statement: Toy.add_comm'
-- expect: refused
-- reason: unsafe
import Toy.Statements

def n : Nat := unsafeBaseIO (pure 3)

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
