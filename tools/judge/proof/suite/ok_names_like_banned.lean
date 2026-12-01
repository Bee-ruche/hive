-- statement: Toy.add_comm'
-- expect: accepted
import Toy.Statements

theorem ratIO_like (a : Nat) : a = a := rfl
theorem processLike (a : Nat) : a + 0 = a := rfl

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
