-- statement: Toy.id_eq'
-- expect: refused
-- reason: universe parameters
import Toy.Statements

universe v w

theorem _root_.Toy.id_eq'.solution {β : Sort v} {γ : Sort w} (b : β) : id b = b := rfl
