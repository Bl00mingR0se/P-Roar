extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
// two-dimensional int arrays
int a[400][400], b[400][400], c[400][400];
int main() {
    for (int i = 0; i < 400; i++)
        for (int j = 0; j < 400; j++) { a[i][j] = i + j; b[i][j] = i - j; }
    for (int i = 0; i < 400; i++)
        for (int j = 0; j < 400; j++) {
            int s = 0;
            for (int k = 0; k < 400; k++) s += a[i][k] * b[k][j];
            c[i][j] = s;
        }
    unsigned long sum = 0;
    for (int i = 0; i < 400; i++)
        for (int j = 0; j < 400; j++) sum = sum * 31 + static_cast<unsigned>(c[i][j]);
    show(sum);
    return 0;
}
