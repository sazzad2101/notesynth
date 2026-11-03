# OCR bake-off on Sazzad's handwriting

Last run 15 October 2026, 21:18.

hw1 = carbohydrates (neat, with chemical structures). hw2 = area of a circle (maths, a diagram, and writing showing through from the back).

| Engine | Page | CER (lower is better) | Key terms | Ghost words leaked | Time | Notes |
|---|---|---|---|---|---|---|
| DeepSeek (deepseek-flash) | hw1 | FAILED | - | - | 138s | RuntimeError: DeepSeek gave no text: empty reply (finish_reason=length) |
| DeepSeek (deepseek-flash) | hw2 | 0.194 | 10/13 | 0 | 10s | 1172 in / 1856 out tokens |
| DeepSeek, no thinking | hw1 | 0.075 | 14/15 | - | 2s | 1146 in / 142 out tokens (0 thinking), ~$0.0003 off-peak |
| DeepSeek, no thinking | hw2 | 0.079 | 12/13 | 0 | 2s | 1146 in / 121 out tokens (0 thinking), ~$0.0002 off-peak |
| DeepSeek, low thinking | hw1 | 0.072 | 14/15 | - | 4s | 1172 in / 318 out tokens (157 thinking), ~$0.0004 off-peak |
| DeepSeek, low thinking | hw2 | 0.109 | 12/13 | 0 | 3s | 1172 in / 269 out tokens (130 thinking), ~$0.0003 off-peak |
| DeepSeek, full thinking | hw1 | 0.171 | 14/15 | - | 21s | 1172 in / 4376 out tokens (4204 thinking), ~$0.0028 off-peak |
| DeepSeek, full thinking | hw2 | 0.127 | 12/13 | 0 | 18s | 1172 in / 3408 out tokens (3280 thinking), ~$0.0022 off-peak |

## Transcriptions

### DeepSeek (deepseek-flash), hw1

```
RuntimeError: DeepSeek gave no text: empty reply (finish_reason=length)
```

### DeepSeek (deepseek-flash), hw2

```
* Area of a Circle:
[box] Area = π r^2

[diagram: three overlapping circles arranged in a triangle formation with a central triangle. The central triangle contains the text "60°". An arrow points from the diagram to the text "area = ?"]

Triangle area = sqrt(S(S-2)(S-2)(S-2)) | S = 2+2+2 / 2
= sqrt(3)                                  | = 3

3 x π/6 = π/2
area = sqrt(3) - π/2
=

[box] H.W: Ex 1.4 (9-56)

[diagram: a circle on a Cartesian coordinate plane. A point on the circle in the first quadrant is labeled (x, y), with dashed lines extending to the axes.]
```

### DeepSeek, no thinking, hw1

```
Carbohydrates:
(,) has aldehyde / ketone
many alcohol groups
polyhydroxy aldehydes
polyhydroxy ketones

-> ends with (-one)
-> if aldehyde (-Aldo)
-> if ketone (-keto)
-> number of carbons
* polysaccharides (more than 20 monosaccharides)

R^1 - C(=O) - H + R^2 - OH -> R^1 - C(OH)(H) - OR^2
hemiacetal

R^1 - C(=O) - R^2 + R^3 - OH -> R^1 - C(OH)(R^2) - OR^3
hemiketal
```

### DeepSeek, no thinking, hw2

```
Area of a Circle:
Area = πr^2

*
[diagram: Three circles arranged around a central triangle. The triangle has a 60° angle marked. An arrow points from the diagram to the text "area=?".]
Triangle area = sqrt(s(s-2)(s-2)(s-2)) | s = (2+2+2)/2 = 3
= sqrt(3)

3 x π/6 = π/2

area = sqrt(3) - π/2
=

H.W: Ex-1.4 (9-56)
```

### DeepSeek, low thinking, hw1

```
[diagram: top line: Date, followed by S M T W T F S]

Carbohydrates:
() has aldehyde / ketone
many alcohol groups
polyhydroxy aldehydes
polyhydroxy ketones

-> ends with (-one)
-> if aldehyde (-Aldo)
-> if ketone (-keto)
-> number of carbons
* polysaccharides (more than 20 monosaccharides)

R^1 - C(=O) - H + R^2 - OH -> R^1 - C(OH)(H) - OR^2
hemiacetal

R^1 - C(=O) - R^2 + R^3 - OH -> R^1 - C(OH)(R^2) - OR^3
hemiketal
```

### DeepSeek, low thinking, hw2

```
Area of a Circle:
Area = π r^2

[diagram: three circles arranged in a triangle formation, with a central triangular region. A dot is placed in the left circle. Labels: "60°" inside the central triangle, "→ area = ?" pointing to the central region.]

Triangle area = sqrt(s(s-2)(s-2)(s-2))    |    s = (2+2+2)/2 = 3
= sqrt(3)

3 x π/6 = π/2

area = sqrt(3) - π/2
=

H.W: Ex - 1.4 (9 - 56)
```

### DeepSeek, full thinking, hw1

```
[ ] Carbohydrates:
  -> has aldehyde / ketone
     many alcohol groups
     polyhydroxy aldehydes
     polyhydroxy ketones

  -> ends with (-one)
  -> if aldehyde (-Aldo)
  -> if ketone (-keto)
  -> number of carbons
* polysaccharides (more than 20 monosaccharides)

      O
      ||
R^1 - C         OH
      |   + R^2 - OH -> R^1 - C - OR^2
      H         |
                H
                hemiacetal

      O
      ||
R^1 - C         OH
      |   + R^3 - OH -> R^1 - C - OR^3
      R^2       |
                R^2
                hemiketal
```

### DeepSeek, full thinking, hw2

```
Area of a Circle:
Area = π r^2
*
[diagram: Triangle with circles at each vertex, "60°" inside]
-> area=?
Triangle area = sqrt(s(s-2)(s-2)(s-2)) | s = (2+2+2)/2
= sqrt(3) | = 3
3 x π/6 = π/2
area = sqrt(3) - π/2
=
H.W: Ex - 1.4 (9 - 56)
[diagram: Circle with axes, radius "r", and an angle marked]
```
