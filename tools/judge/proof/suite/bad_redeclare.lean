-- statement: Toy.add_comm'
-- expect: refused
-- reason: already been declared
import Toy.Statements

theorem Toy.add_comm' (a b : Nat) : a + b = b + a := by omega
