/* kp207d: call MATLAB's own LAPACK (libmwlapack, ILP64) for the stages of a real non-symmetric `eig` (dgeev) and
 * of `inv` (dgetrf + dgetri + dgecon), so the P2-07d stage-0 probe can find which routines MATLAB uses and model their
 * stages. Only routine names and argument lists are used here. Build: mex -R2018a kp207d.c -lmwlapack -lmwblas
 *
 * libmwlapack of R2026b Update 1 exports dtrevc_ but NOT dtrevc3_ (battery B run 49880400254: `undefined reference to
 * dtrevc3_`; the recorded export list has dtrevc_). So the eigenvector stage is called through dtrevc_ (no workspace
 * argument; work of 3n). The blocked back-transform of dtrevc3 cannot be called on its own; it is covered only end to
 * end by dgeev_ / dgeevx_ / eig. tools/mex_symcheck.py checks every symbol below against the libraries before any part.
 *
 *   v                      = kp207d('ilaenv', ispec, name, opts, n1, n2, n3, n4)
 *   v                      = kp207d('iparmq', ispec, name, opts, n, ilo, ihi, lwork)
 *   [wr, wi, VR, info]     = kp207d('geev', A)                       jobvl 'N', jobvr 'V', optimal workspace
 *   [wr, wi, VR, ilo, ihi, scale, abnrm, info] = kp207d('geevx', A, balanc)     sense 'N'
 *   [Ab, ilo, ihi, scale, info] = kp207d('gebal', A, job)
 *   [Ah, tau, info]        = kp207d('gehrd', A, ilo, ihi)            optimal workspace
 *   [Ah, tau, info]        = kp207d('gehrd_lw', A, ilo, ihi, lwork)  given workspace
 *   [Q, info]              = kp207d('orghr', Ah, tau, ilo, ihi)
 *   [T, Z, wr, wi, info]   = kp207d('hseqr', H, Z, ilo, ihi, job, compz)   workspace max(optimal, 11 n)
 *   [VR, m, info]          = kp207d('trevc', T, Z, howmny)           dtrevc_ side 'R'; howmny 'B' = back-transform
 *                                                                          into Z, 'A' = eigenvectors of T (Z unused)
 *   [V, info]              = kp207d('gebak', scale, ilo, ihi, V, side)     job 'B'
 *   [LU, ipiv, info]       = kp207d('getrf', A)
 *   [Ai, info]             = kp207d('getri', LU, ipiv)                optimal workspace
 *   rc                     = kp207d('gecon', LU, anorm)               norm '1'
 *   v                      = kp207d('lange1', A)                      1-norm
 * Every routine's info is returned, never raised. Arrays are real double; ipiv and tau are doubles on the MATLAB side.
 */
#include "mex.h"
#include <stddef.h>
#include <string.h>
#include <stdlib.h>
typedef ptrdiff_t I;
extern I ilaenv_(const I *, const char *, const char *, const I *, const I *, const I *, const I *, size_t, size_t);
extern I iparmq_(const I *, const char *, const char *, const I *, const I *, const I *, const I *, size_t, size_t);
extern void dgeev_(const char *, const char *, const I *, double *, const I *, double *, double *, double *, const I *, double *,
                   const I *, double *, const I *, I *);
extern void dgeevx_(const char *, const char *, const char *, const char *, const I *, double *, const I *, double *, double *,
                    double *, const I *, double *, const I *, I *, I *, double *, double *, double *, double *, double *,
                    const I *, I *, I *);
extern void dgebal_(const char *, const I *, double *, const I *, I *, I *, double *, I *);
extern void dgehrd_(const I *, const I *, const I *, double *, const I *, double *, double *, const I *, I *);
extern void dorghr_(const I *, const I *, const I *, double *, const I *, const double *, double *, const I *, I *);
extern void dhseqr_(const char *, const char *, const I *, const I *, const I *, double *, const I *, double *, double *, double *,
                    const I *, double *, const I *, I *);
extern void dtrevc_(const char *, const char *, I *, const I *, double *, const I *, double *, const I *, double *, const I *,
                    const I *, I *, double *, I *);
extern void dgebak_(const char *, const char *, const I *, const I *, const I *, const double *, const I *, double *, const I *, I *);
extern void dgetrf_(const I *, const I *, double *, const I *, I *, I *);
extern void dgetri_(const I *, double *, const I *, const I *, double *, const I *, I *);
extern void dgecon_(const char *, const I *, const double *, const I *, const double *, double *, double *, I *, I *);
extern double dlange_(const char *, const I *, const I *, const double *, const I *, double *);

static int is(const char *a, const char *b) { return strcmp(a, b) == 0; }
static void str(const mxArray *a, char *buf, size_t n, const char *what) {
    if (!mxIsChar(a) || mxGetString(a, buf, n)) mexErrMsgIdAndTxt("kp207d:arg", "%s must be a short char", what);
}
static double num(const mxArray *a, const char *what) {
    if (!mxIsDouble(a) || mxIsComplex(a) || mxGetNumberOfElements(a) != 1) mexErrMsgIdAndTxt("kp207d:arg", "%s must be a real scalar", what);
    return mxGetScalar(a);
}
static mxArray *square(const mxArray *a, I *n, const char *what) {
    if (!mxIsDouble(a) || mxIsComplex(a) || mxGetM(a) != mxGetN(a)) mexErrMsgIdAndTxt("kp207d:arg", "%s must be real square double", what);
    *n = (I)mxGetM(a);
    return mxDuplicateArray(a);
}
static mxArray *col(I n, const double *src) {
    mxArray *o = mxCreateDoubleMatrix((mwSize)(n > 0 ? n : 0), 1, mxREAL);
    if (n > 0 && src) memcpy(mxGetPr(o), src, (size_t)n * sizeof(double));
    return o;
}
static mxArray *idx(const I *src, I n) {
    mxArray *o = mxCreateDoubleMatrix((mwSize)(n > 0 ? n : 0), 1, mxREAL);
    for (I i = 0; i < n; i++) mxGetPr(o)[i] = (double)src[i];
    return o;
}
static double *vec(const mxArray *a, I want, const char *what) {
    if (!mxIsDouble(a) || (I)mxGetNumberOfElements(a) < want) mexErrMsgIdAndTxt("kp207d:arg", "%s is too short", what);
    return mxGetPr(a);
}

void mexFunction(int nlhs, mxArray *plhs[], int nrhs, const mxArray *prhs[]) {
    char mode[16], c1[8] = "N", c2[8] = "N";
    I n = 0, info = 0, lw = -1;
    double wq = 0;
    if (nrhs < 2) mexErrMsgIdAndTxt("kp207d:arg", "kp207d(mode, ...)");
    str(prhs[0], mode, sizeof mode, "mode");
#define NEED(k) do { if (nrhs < (k)) mexErrMsgIdAndTxt("kp207d:arg", "%s needs %d arguments", mode, (k) - 1); } while (0)

    if (is(mode, "ilaenv") || is(mode, "iparmq")) {
        char name[16], opts[8];
        NEED(is(mode, "ilaenv") ? 8 : 8);
        str(prhs[2], name, sizeof name, "name");
        str(prhs[3], opts, sizeof opts, "opts");
        I ispec = (I)num(prhs[1], "ispec"), a1 = (I)num(prhs[4], "a1"), a2 = (I)num(prhs[5], "a2"), a3 = (I)num(prhs[6], "a3"),
          a4 = (I)num(prhs[7], "a4");
        I v = is(mode, "ilaenv") ? ilaenv_(&ispec, name, opts, &a1, &a2, &a3, &a4, strlen(name), strlen(opts))
                                 : iparmq_(&ispec, name, opts, &a1, &a2, &a3, &a4, strlen(name), strlen(opts));
        plhs[0] = mxCreateDoubleScalar((double)v);
        return;
    }
    if (is(mode, "geev")) {
        mxArray *A = square(prhs[1], &n, "A");
        I lda = n > 0 ? n : 1, one = 1;
        double *wr = mxCalloc(lda, sizeof(double)), *wi = mxCalloc(lda, sizeof(double)), dummy = 0;
        mxArray *VR = mxCreateDoubleMatrix((mwSize)n, (mwSize)n, mxREAL);
        dgeev_("N", "V", &n, mxGetPr(A), &lda, wr, wi, &dummy, &one, mxGetPr(VR), &lda, &wq, &lw, &info);
        lw = (I)wq;
        double *work = mxMalloc((size_t)lw * sizeof(double));
        dgeev_("N", "V", &n, mxGetPr(A), &lda, wr, wi, &dummy, &one, mxGetPr(VR), &lda, work, &lw, &info);
        plhs[0] = col(n, wr);
        if (nlhs > 1) plhs[1] = col(n, wi);
        if (nlhs > 2) plhs[2] = VR;
        if (nlhs > 3) plhs[3] = mxCreateDoubleScalar((double)info);
        return;
    }
    if (is(mode, "geevx")) {
        NEED(3);
        str(prhs[2], c1, sizeof c1, "balanc");
        mxArray *A = square(prhs[1], &n, "A");
        I lda = n > 0 ? n : 1, one = 1, ilo = 0, ihi = 0;
        double *wr = mxCalloc(lda, sizeof(double)), *wi = mxCalloc(lda, sizeof(double)), *scale = mxCalloc(lda, sizeof(double)),
               dummy = 0, abnrm = 0, rcn = 0;
        double *rce = mxCalloc(lda, sizeof(double)), *rcv = mxCalloc(lda, sizeof(double));
        I *iw = mxCalloc(2 * lda, sizeof(I));
        mxArray *VR = mxCreateDoubleMatrix((mwSize)n, (mwSize)n, mxREAL);
        dgeevx_(c1, "N", "V", "N", &n, mxGetPr(A), &lda, wr, wi, &dummy, &one, mxGetPr(VR), &lda, &ilo, &ihi, scale, &abnrm, rce, rcv,
                &wq, &lw, iw, &info);
        lw = (I)wq;
        double *work = mxMalloc((size_t)lw * sizeof(double));
        dgeevx_(c1, "N", "V", "N", &n, mxGetPr(A), &lda, wr, wi, &dummy, &one, mxGetPr(VR), &lda, &ilo, &ihi, scale, &abnrm, rce, rcv,
                work, &lw, iw, &info);
        (void)rcn;
        plhs[0] = col(n, wr);
        if (nlhs > 1) plhs[1] = col(n, wi);
        if (nlhs > 2) plhs[2] = VR;
        if (nlhs > 3) plhs[3] = mxCreateDoubleScalar((double)ilo);
        if (nlhs > 4) plhs[4] = mxCreateDoubleScalar((double)ihi);
        if (nlhs > 5) plhs[5] = col(n, scale);
        if (nlhs > 6) plhs[6] = mxCreateDoubleScalar(abnrm);
        if (nlhs > 7) plhs[7] = mxCreateDoubleScalar((double)info);
        return;
    }
    if (is(mode, "gebal")) {
        NEED(3);
        str(prhs[2], c1, sizeof c1, "job");
        mxArray *A = square(prhs[1], &n, "A");
        I lda = n > 0 ? n : 1, ilo = 0, ihi = 0;
        double *scale = mxCalloc(lda, sizeof(double));
        dgebal_(c1, &n, mxGetPr(A), &lda, &ilo, &ihi, scale, &info);
        plhs[0] = A;
        if (nlhs > 1) plhs[1] = mxCreateDoubleScalar((double)ilo);
        if (nlhs > 2) plhs[2] = mxCreateDoubleScalar((double)ihi);
        if (nlhs > 3) plhs[3] = col(n, scale);
        if (nlhs > 4) plhs[4] = mxCreateDoubleScalar((double)info);
        return;
    }
    if (is(mode, "gehrd") || is(mode, "gehrd_lw")) {
        NEED(is(mode, "gehrd") ? 4 : 5);
        mxArray *A = square(prhs[1], &n, "A");
        I lda = n > 0 ? n : 1, ilo = (I)num(prhs[2], "ilo"), ihi = (I)num(prhs[3], "ihi");
        double *tau = mxCalloc(lda, sizeof(double));
        dgehrd_(&n, &ilo, &ihi, mxGetPr(A), &lda, tau, &wq, &lw, &info);
        lw = is(mode, "gehrd") ? (I)wq : (I)num(prhs[4], "lwork");
        double *work = mxMalloc((size_t)(lw > 1 ? lw : 1) * sizeof(double));
        dgehrd_(&n, &ilo, &ihi, mxGetPr(A), &lda, tau, work, &lw, &info);
        plhs[0] = A;
        if (nlhs > 1) plhs[1] = col(n - 1, tau);
        if (nlhs > 2) plhs[2] = mxCreateDoubleScalar((double)info);
        return;
    }
    if (is(mode, "orghr")) {
        NEED(5);
        mxArray *A = square(prhs[1], &n, "Ah");
        I lda = n > 0 ? n : 1, ilo = (I)num(prhs[3], "ilo"), ihi = (I)num(prhs[4], "ihi");
        double *tau = vec(prhs[2], n - 1, "tau");
        dorghr_(&n, &ilo, &ihi, mxGetPr(A), &lda, tau, &wq, &lw, &info);
        lw = (I)wq;
        double *work = mxMalloc((size_t)(lw > 1 ? lw : 1) * sizeof(double));
        dorghr_(&n, &ilo, &ihi, mxGetPr(A), &lda, tau, work, &lw, &info);
        plhs[0] = A;
        if (nlhs > 1) plhs[1] = mxCreateDoubleScalar((double)info);
        return;
    }
    if (is(mode, "hseqr")) {
        NEED(7);
        str(prhs[5], c1, sizeof c1, "job");
        str(prhs[6], c2, sizeof c2, "compz");
        mxArray *H = square(prhs[1], &n, "H"), *Z = square(prhs[2], &n, "Z");
        I lda = n > 0 ? n : 1, ilo = (I)num(prhs[3], "ilo"), ihi = (I)num(prhs[4], "ihi");
        double *wr = mxCalloc(lda, sizeof(double)), *wi = mxCalloc(lda, sizeof(double));
        dhseqr_(c1, c2, &n, &ilo, &ihi, mxGetPr(H), &lda, wr, wi, mxGetPr(Z), &lda, &wq, &lw, &info);
        lw = (I)wq > 11 * n ? (I)wq : 11 * n;
        double *work = mxMalloc((size_t)(lw > 1 ? lw : 1) * sizeof(double));
        dhseqr_(c1, c2, &n, &ilo, &ihi, mxGetPr(H), &lda, wr, wi, mxGetPr(Z), &lda, work, &lw, &info);
        plhs[0] = H;
        if (nlhs > 1) plhs[1] = Z;
        if (nlhs > 2) plhs[2] = col(n, wr);
        if (nlhs > 3) plhs[3] = col(n, wi);
        if (nlhs > 4) plhs[4] = mxCreateDoubleScalar((double)info);
        return;
    }
    if (is(mode, "trevc")) {
        NEED(4);
        str(prhs[3], c1, sizeof c1, "howmny");
        mxArray *T = square(prhs[1], &n, "T"), *Z = square(prhs[2], &n, "Z");
        I lda = n > 0 ? n : 1, mm = n, m = 0;
        I sel = 0;
        double *work = mxMalloc((size_t)(3 * n > 1 ? 3 * n : 1) * sizeof(double));
        dtrevc_("R", c1, &sel, &n, mxGetPr(T), &lda, &wq, &lda, mxGetPr(Z), &lda, &mm, &m, work, &info);
        plhs[0] = Z;
        if (nlhs > 1) plhs[1] = mxCreateDoubleScalar((double)m);
        if (nlhs > 2) plhs[2] = mxCreateDoubleScalar((double)info);
        return;
    }
    if (is(mode, "gebak")) {
        NEED(6);
        str(prhs[5], c1, sizeof c1, "side");
        mxArray *V = mxDuplicateArray(prhs[4]);
        n = (I)mxGetM(V);
        I m = (I)mxGetN(V), ldv = n > 0 ? n : 1, ilo = (I)num(prhs[2], "ilo"), ihi = (I)num(prhs[3], "ihi");
        double *scale = vec(prhs[1], n, "scale");
        dgebak_("B", c1, &n, &ilo, &ihi, scale, &m, mxGetPr(V), &ldv, &info);
        plhs[0] = V;
        if (nlhs > 1) plhs[1] = mxCreateDoubleScalar((double)info);
        return;
    }
    if (is(mode, "getrf")) {
        mxArray *A = square(prhs[1], &n, "A");
        I lda = n > 0 ? n : 1;
        I *ip = mxCalloc(lda, sizeof(I));
        dgetrf_(&n, &n, mxGetPr(A), &lda, ip, &info);
        plhs[0] = A;
        if (nlhs > 1) plhs[1] = idx(ip, n);
        if (nlhs > 2) plhs[2] = mxCreateDoubleScalar((double)info);
        return;
    }
    if (is(mode, "getri")) {
        NEED(3);
        mxArray *A = square(prhs[1], &n, "LU");
        I lda = n > 0 ? n : 1;
        I *ip = mxCalloc(lda, sizeof(I));
        double *pv = vec(prhs[2], n, "ipiv");
        for (I i = 0; i < n; i++) ip[i] = (I)pv[i];
        dgetri_(&n, mxGetPr(A), &lda, ip, &wq, &lw, &info);
        lw = (I)wq;
        double *work = mxMalloc((size_t)(lw > 1 ? lw : 1) * sizeof(double));
        dgetri_(&n, mxGetPr(A), &lda, ip, work, &lw, &info);
        plhs[0] = A;
        if (nlhs > 1) plhs[1] = mxCreateDoubleScalar((double)info);
        return;
    }
    if (is(mode, "gecon")) {
        NEED(3);
        mxArray *A = square(prhs[1], &n, "LU");
        I lda = n > 0 ? n : 1;
        double anorm = num(prhs[2], "anorm"), rc = 0;
        double *work = mxCalloc(4 * lda, sizeof(double));
        I *iw = mxCalloc(lda, sizeof(I));
        dgecon_("1", &n, mxGetPr(A), &lda, &anorm, &rc, work, iw, &info);
        plhs[0] = mxCreateDoubleScalar(rc);
        if (nlhs > 1) plhs[1] = mxCreateDoubleScalar((double)info);
        return;
    }
    if (is(mode, "lange1")) {
        mxArray *A = square(prhs[1], &n, "A");
        I lda = n > 0 ? n : 1;
        double *work = mxCalloc(lda, sizeof(double));
        plhs[0] = mxCreateDoubleScalar(dlange_("1", &n, &n, mxGetPr(A), &lda, work));
        return;
    }
    mexErrMsgIdAndTxt("kp207d:mode", "unknown mode %s", mode);
}
