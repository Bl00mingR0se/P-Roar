extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
// 64-bit loops, shifts and tests
int main() {
    int best = 0;
    unsigned long at = 0;
    for (unsigned long n = 1; n < 2000000; n++) {
        unsigned long v = n;
        int steps = 0;
        while (v != 1) {
            v = (v & 1) ? 3 * v + 1 : v >> 1;
            steps++;
        }
        if (steps > best) { best = steps; at = n; }
    }
    show(at);
    show(best);
    return 0;
}
