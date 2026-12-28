extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
long solve(int row, int n, int cols, int d1, int d2) {
    if (row == n) return 1;
    long c = 0;
    for (int i = 0; i < n; i++) {
        int a = 1 << i, b = 1 << (row + i), e = 1 << (row - i + n);
        if ((cols & a) || (d1 & b) || (d2 & e)) continue;
        c += solve(row + 1, n, cols | a, d1 | b, d2 | e);
    }
    return c;
}
int main() { show(solve(0, 13, 0, 0, 0)); return 0; }
