"""
Create the tables and seed one demo class.

    python scripts/init_db.py           # create tables, seed if empty
    python scripts/init_db.py --reset   # drop everything and start clean

The four student notes below are invented demo data, written to contain the
things the pipeline must handle: overlap, one genuine disagreement, and points
only one student wrote down. They are NOT the evaluation corpus - that is built
separately and frozen.

A second institution is seeded with nothing in it. Its only job is to make
tenancy visible: nothing from it should ever appear in APU's queries.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from notesynth.db import (Class, Enrollment, Institution, Module, Note,  # noqa: E402
                          SessionLocal, Topic, User, create_all)

NOTES = {
    "Aisyah (demo)": """Backprop = how the network works out the gradient of the loss wrt every weight
two passes: forward pass computes output and loss, backward pass sends the error back
uses chain rule over and over, layer by layer
gradient at a layer = gradient from layer above x local derivative of the activation
weights are updated AFTER the whole backward pass finishes
learning rate controls how big each update step is""",

    "Daniel (demo)": """- backpropagation computes gradients of the loss for all weights so gradient descent can update them
- forward pass first to get the loss
- then the error goes backwards from the output layer to the input layer
- it is basically the chain rule
- the weights get updated layer by layer while the error moves backwards
- sigmoid saturates so its derivative is near zero, giving vanishing gradients in early layers""",

    "Mei Ling (demo)": """Backpropagation calculates the gradient of the loss function with respect to each weight.
It applies the chain rule repeatedly, starting from the output layer and moving backwards.
Weights are updated once the full backward pass is complete.
The backward pass costs roughly the same as the forward pass, which is why deep networks are trainable.
If all weights start at the same value, every neuron in a layer learns the same thing.""",

    "Arjun (demo)": """forward pass gives the loss
backward pass gives the gradients using the chain rule
update the weights after the backward pass is done, not during it
vanishing gradients happen with sigmoid and tanh because their derivatives get very small
using ReLU reduces the vanishing gradient problem
if the learning rate is too high the training diverges""",
}


def main():
    reset = "--reset" in sys.argv
    create_all(reset=reset)
    with SessionLocal() as s:
        if s.scalar(select(Institution)) and not reset:
            print("Already seeded. Use --reset to start clean.")
            return

        apu = Institution(name="Asia Pacific University", email_domain="mail.apu.edu.my")
        other = Institution(name="Demo University", email_domain="demo-university.example")
        s.add_all([apu, other]); s.flush()

        lecturer = User(institution_id=apu.id, email="lecturer.demo@mail.apu.edu.my",
                        display_name="Demo Lecturer", role="lecturer")
        s.add(lecturer); s.flush()

        students = []
        for i, name in enumerate(NOTES):
            u = User(institution_id=apu.id, email=f"student{i + 1}.demo@mail.apu.edu.my",
                     display_name=name, role="student")
            s.add(u); students.append(u)
        s.flush()

        cls = Class(institution_id=apu.id, owner_id=lecturer.id, rep_id=students[0].id,
                    code="CT087-3-3", name="Machine Learning", join_code="ML-DEMO-01")
        s.add(cls); s.flush()
        for u in students:
            s.add(Enrollment(user_id=u.id, class_id=cls.id))

        mod = Module(class_id=cls.id, title="Week 3 - Neural Networks", seq=1)
        s.add(mod); s.flush()
        topic = Topic(module_id=mod.id, title="Backpropagation", seq=1)
        s.add(topic); s.flush()

        for u in students:
            s.add(Note(topic_id=topic.id, author_id=u.id, raw_text=NOTES[u.display_name],
                       source_type="typed", status="contributed"))
        s.commit()
        print(f"Seeded: 2 institutions, 1 lecturer, {len(students)} students, "
              f"class {cls.code}, topic '{topic.title}' (id {topic.id}) with {len(students)} notes.")


if __name__ == "__main__":
    main()
