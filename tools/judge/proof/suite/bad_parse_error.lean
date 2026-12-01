-- statement: Toy.add_comm'
-- expect: refused
-- reason: a parse error
import Toy.Statements

theorem helper : True := trivial
foo bar baz

theorem _root_.Toy.add_comm'.solution (a b : Nat) : a + b = b + a := Nat.add_comm a b
