-- statement: Toy.add_comm'
-- expect: refused
-- reason: IO.println
import Toy.Statements

def say : Nat := match IO.println with | _ => 0

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
