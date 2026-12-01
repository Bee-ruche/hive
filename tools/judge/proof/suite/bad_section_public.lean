-- statement: Toy.add_comm'
-- expect: refused
-- reason: a section marked public
import Toy.Statements

public section
theorem helper : 1 = 1 := rfl
end

theorem _root_.Toy.add_comm'.solution (a b : Nat) : a + b = b + a := Nat.add_comm a b
