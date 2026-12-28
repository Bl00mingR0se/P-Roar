extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
int L[1100000], R[1100000];
int used = 0;
int make(int d) { int n = used++; if (d == 0) { L[n] = -1; R[n] = -1; } else { L[n] = make(d - 1); R[n] = make(d - 1); } return n; }
int check(int n) { return L[n] < 0 ? 1 : 1 + check(L[n]) + check(R[n]); }
int main() {
    long s = 0;
    for (int k = 0; k < 20; k++) { used = 0; int t = make(18); s += check(t); }
    show(s);
    return 0;
}
