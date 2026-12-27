package app.core

fun area(s: Shape): Int = when (s) {
    is Circle -> rounded(3.14159 * s.r * s.r)
    is Square -> s.side * s.side
    Dot -> 0
}
