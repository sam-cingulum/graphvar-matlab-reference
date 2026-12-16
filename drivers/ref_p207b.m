function ref_p207b(bctDir, gvDir, inDir, outDir, part)
% P2-07 battery B and the 07d stage-0 probe (R2026b). Inputs: inDir/p207b_<part>.json (tools/gen_p207b.py).
% Writes outDir/p207b_<part>.jsonl, one JSON record per line. Arrays of more than 4,096 words go to outDir/blobs as
% big-endian binary64 files; smaller ones are {size, hex}. Complex outputs are split into <name>_re and <name>_im.
% BCT 2019-03-03 is first on the path; GraphVar's own helpers (src/gui/helper) are also on it.
%   env    versions; ilaenv (DGEHRD, DORGHR, DTREVC, DGEBAL) and iparmq tables for DHSEQR, n = 2..400
%   stage  real non-symmetric eig, stage by stage (07d stage 0, stages A to G): eig, dgeev, dgeevx, dgebal, dgehrd, dorghr,
%          dhseqr, dtrevc (libmwlapack has no dtrevc3_; 'B' back-transforms into Z, 'A' gives the eigenvectors of T), dgebak
%   inv    inv, dgetrf, dgecon, dgetri, lu, rcond, M\eye, and the warnings (stage H)
%   mld    diag(d)\A against A./d and A.*(1./d), with special values (stage I)
%   mfpt   BCT mean_first_passage_time and GraphVar mean_first_passage_time2, with diag\W and eig(P.') recorded
%   log    distance_wei_floyd(D,'log') and the corrected range check of DEVIATIONS row 47, with how MATLAB renders the
%          error text with one argument and with an identifier
%   misc   kcore_bu / kcore_bd at special k (NaN, negative, non-integer, Inf, -0)
% Notes are recorded; nothing here is a copy of BCT or GraphVar code. The kp207d MEX calls LAPACK routines by name only.
% The MEX files are built once, before any part, by build_mex_all (drivers/build_mex_all.m) into outDir/mex; a part never
% compiles, it only finds them and stops loudly if they are missing.
gvHelp = fullfile(gvDir, 'src', 'gui', 'helper');
addpath(gvHelp);
addpath(bctDir);
if ~isfolder(outDir), mkdir(outDir); end
if ~isfolder(fullfile(outDir, 'blobs')), mkdir(fullfile(outDir, 'blobs')); end
out = fullfile(outDir, ['p207b_' part '.jsonl']);
if isfile(out), delete(out); end
q = jsondecode(fileread(fullfile(inDir, ['p207b_' part '.json'])));
switch part
    case 'env', use_mex(outDir); do_env(out, outDir);
    case 'stage', use_mex(outDir); do_stage(out, outDir, q);
    case 'inv', use_mex(outDir); do_inv(out, outDir, q);
    case 'mld', do_mld(out, outDir, q);
    case 'mfpt', do_mfpt(out, outDir, q);
    case 'log', do_log(out, outDir, q);
    case 'misc', do_misc(out, outDir, q);
    otherwise, error('ref_p207b:part', 'unknown part %s', part);
end
end

function use_mex(outDir)
mexDir = fullfile(outDir, 'mex');
addpath(mexDir);
if exist('kp207d', 'file') ~= 3
    error('ref_p207b:nomex', 'kp207d MEX not found in %s (build_mex_all must run before every part)', mexDir);
end
end

function do_env(out, outDir)
rec = newrec('p207b-env', 'env');
rec.notes.version = version;
rec.notes.blas = version('-blas');
rec.notes.lapack = version('-lapack');
ns = (2:400)';
rec.outputs.n = ns;
nm = {'DGEHRD', 'DORGHR', 'DTREVC', 'DGEBAL'};
for a = 1:numel(nm)
    for ispec = 1:3
        rec.outputs.(sprintf('%s_%d', lower(nm{a}), ispec)) = arrayfun(@(n) ila(ispec, nm{a}, ' ', n, 1, n, -1), ns);
    end
end
for ispec = 12:16
    rec.outputs.(sprintf('iparmq_%d', ispec)) = arrayfun(@(n) ipq(ispec, 'DHSEQR', 'SV', n, 1, n, n), ns);
    rec.outputs.(sprintf('ilaenv_hseqr_%d', ispec)) = arrayfun(@(n) ila(ispec, 'DHSEQR', 'SV', n, 1, n, n), ns);
end
rec.outputs.ilaenv_hseqr_nmin = arrayfun(@(n) ila(12, 'DHSEQR', 'EN', n, 1, n, n), ns);
rec.notes.sanity_ilaenv_sytrd = ila(1, 'DSYTRD', 'U', 100, -1, -1, -1);
emit(out, outDir, rec);
end

function do_stage(out, outDir, q)
mats = cellify(q.mats);
for k = 1:numel(mats)
    m = mats{k};
    n = m.n;
    A = reshape(hex2num(cellstr(m.A)), n, n);
    rec = newrec(['p207b-stage-' m.name], 'stage');
    rec.family = m.family; rec.n = n;
    try
        rec.outputs.lam = eig(A);
        [V, D] = eig(A);
        rec.outputs.V = V;
        rec.outputs.d = diag(D);
        rec.notes.eig_complex = double(~isreal(V) || ~isreal(D));
    catch err
        rec.error = errs(err);
    end
    try
        [wr, wi, VR, info] = kp207d('geev', A);
        rec.outputs.geev_wr = wr; rec.outputs.geev_wi = wi; rec.outputs.geev_VR = VR;
        rec.notes.geev_info = info;
    catch err
        rec.notes.geev_error = errtxt(err);
    end
    if n <= 129
        bal = {'N', 'P', 'S', 'B'};
        for b = 1:4
            try
                [wr, wi, VR, ilo, ihi, sc, abn, info] = kp207d('geevx', A, bal{b});
                tag = ['geevx' bal{b}];
                rec.outputs.([tag '_wr']) = wr; rec.outputs.([tag '_wi']) = wi; rec.outputs.([tag '_VR']) = VR;
                rec.outputs.([tag '_scale']) = sc;
                rec.outputs.([tag '_ilohi']) = [ilo; ihi; abn; info];
            catch err
                rec.notes.(['geevx' bal{b} '_error']) = errtxt(err);
            end
        end
    end
    try
        [Ab, ilo, ihi, sc, info] = kp207d('gebal', A, 'B');
        rec.outputs.gebal_A = Ab; rec.outputs.gebal_scale = sc; rec.outputs.gebal_ilohi = [ilo; ihi; info];
        [Ah, tau, info] = kp207d('gehrd', Ab, ilo, ihi);
        rec.outputs.gehrd_A = Ah; rec.outputs.gehrd_tau = tau; rec.notes.gehrd_info = info;
        if n >= 20
            [Ah1, tau1, ~] = kp207d('gehrd_lw', Ab, ilo, ihi, max(1, n));
            rec.outputs.gehrd_minw_A = Ah1; rec.outputs.gehrd_minw_tau = tau1;
        end
        [Qm, info] = kp207d('orghr', Ah, tau, ilo, ihi);
        rec.outputs.orghr_Q = Qm; rec.notes.orghr_info = info;
        H = triu(Ah, -1);
        [T, Z, wr, wi, info] = kp207d('hseqr', H, Qm, ilo, ihi, 'S', 'V');
        rec.outputs.hseqr_T = T; rec.outputs.hseqr_Z = Z; rec.outputs.hseqr_wr = wr; rec.outputs.hseqr_wi = wi;
        rec.notes.hseqr_info = info;
        [VRt, mm, info] = kp207d('trevc', T, Z, 'B');
        rec.outputs.trevc_VR = VRt; rec.notes.trevc_m = mm; rec.notes.trevc_info = info;
        [VRx, ~, info] = kp207d('trevc', T, zeros(n), 'A');
        rec.outputs.trevc_X = VRx; rec.notes.trevc_X_info = info;
        [Vb, info] = kp207d('gebak', sc, ilo, ihi, VRt, 'R');
        rec.outputs.gebak_V = Vb; rec.notes.gebak_info = info;
    catch err
        rec.notes.stages_error = errtxt(err);
    end
    emit(out, outDir, rec);
end
end

function do_inv(out, outDir, q)
mats = cellify(q.mats);
for k = 1:numel(mats)
    m = mats{k};
    n = m.n;
    M = reshape(hex2num(cellstr(m.A)), n, n);
    rec = newrec(['p207b-inv-' m.name], 'inv');
    rec.family = m.family; rec.n = n;
    lastwarn('', '');
    try
        X = inv(M);
        rec.outputs.inv = X;
    catch err
        rec.error = errs(err);
    end
    [wm, wid] = lastwarn;
    rec.notes.inv_warn_msg = wm; rec.notes.inv_warn_id = wid;
    lastwarn('', '');
    try
        rec.outputs.rcond = rcond(M);
    catch err
        rec.notes.rcond_error = errtxt(err);
    end
    [wm, wid] = lastwarn;
    rec.notes.rcond_warn_msg = wm; rec.notes.rcond_warn_id = wid;
    try
        [LU, ip, info] = kp207d('getrf', M);
        an = kp207d('lange1', M);
        rec.outputs.getrf_LU = LU; rec.outputs.getrf_ipiv = ip; rec.notes.getrf_info = info; rec.outputs.anorm = an;
        if info == 0
            rec.outputs.gecon = kp207d('gecon', LU, an);
            [Ai, info2] = kp207d('getri', LU, ip);
            rec.outputs.getri_inv = Ai; rec.notes.getri_info = info2;
        end
    catch err
        rec.notes.getrf_error = errtxt(err);
    end
    if n <= 129
        lastwarn('', '');
        try
            [L, U, p] = lu(M, 'vector');
            rec.outputs.lu_L = L; rec.outputs.lu_U = U; rec.outputs.lu_p = p(:);
            X2 = M \ eye(n);
            rec.outputs.mldiv_eye = X2;
        catch err
            rec.notes.lu_error = errtxt(err);
        end
        [wm, wid] = lastwarn;
        rec.notes.lu_warn_msg = wm; rec.notes.lu_warn_id = wid;
    end
    emit(out, outDir, rec);
end
end

function do_mld(out, outDir, q)
cs = cellify(q.cases);
for k = 1:numel(cs)
    c = cs{k};
    n = c.n;
    d = hex2num(cellstr(c.d)); d = d(:);
    A = reshape(hex2num(cellstr(c.A)), n, n);
    rec = newrec(c.case, 'mld');
    rec.n = n;
    lastwarn('', '');
    try
        rec.outputs.mldiv = diag(d) \ A;
    catch err
        rec.error = errs(err);
    end
    [wm, wid] = lastwarn;
    rec.notes.warn_msg = wm; rec.notes.warn_id = wid;
    rec.outputs.d = d;
    rec.outputs.rdiv = A ./ d;
    rec.outputs.rmul = A .* (1 ./ d);
    emit(out, outDir, rec);
end
end

function do_mfpt(out, outDir, q)
gs = cellify(q.graphs);
for k = 1:numel(gs)
    g = gs{k};
    n = g.n;
    W = reshape(hex2num(cellstr(g.W)), n, n);
    rec = newrec(['p207b-mfpt-' g.name], 'mfpt');
    rec.family = g.family; rec.n = n;
    rec.outputs.rowsum = sum(W, 2);
    lastwarn('', '');
    try
        P = diag(sum(W, 2)) \ W;
        rec.outputs.P = P;
        [V, D] = eig(P.');
        rec.outputs.V = V;
        rec.outputs.d = diag(D);
    catch err
        rec.notes.prim_error = errtxt(err);
    end
    [wm, wid] = lastwarn;
    rec.notes.prim_warn_msg = wm; rec.notes.prim_warn_id = wid;
    lastwarn('', '');
    try
        rec.outputs.mfpt = mean_first_passage_time(W);
    catch err
        rec.notes.bct_error = errtxt(err);
        rec.notes.bct_error_id = err.identifier;
    end
    [wm, wid] = lastwarn;
    rec.notes.bct_warn_msg = wm; rec.notes.bct_warn_id = wid;
    lastwarn('', '');
    try
        rec.outputs.mfpt2 = mean_first_passage_time2(W);
    catch err
        rec.notes.gv_error = errtxt(err);
        rec.notes.gv_error_id = err.identifier;
    end
    [wm, wid] = lastwarn;
    rec.notes.gv_warn_msg = wm; rec.notes.gv_warn_id = wid;
    emit(out, outDir, rec);
end
end

function do_log(out, outDir, q)
txt = 'connection-strengths must be in the interval [0,1) to use the transform -log(w_ij) \n';
rec = newrec('p207b-log-errtext', 'logerr');
try
    error(txt);
catch err
    rec.notes.one_arg_message = err.message; rec.notes.one_arg_id = err.identifier;
end
try
    error('GV:measure:logRange', txt);
catch err
    rec.notes.id_arg_message = err.message; rec.notes.id_arg_id = err.identifier;
end
try
    error('GV:measure:logRange', '%s', txt);
catch err
    rec.notes.id_fmt_message = err.message; rec.notes.id_fmt_id = err.identifier;
end
emit(out, outDir, rec);
ms = cellify(q.mats);
for k = 1:numel(ms)
    m = ms{k};
    n = m.n;
    D = reshape(hex2num(cellstr(m.D)), n, n);
    rec = newrec(['p207b-log-' m.name], 'log');
    rec.n = n;
    rec.notes.out_of_range = double(any(D(:) < 0 | D(:) > 1));
    try
        [S, H, P] = distance_wei_floyd(D, 'log');
        rec.outputs.S = S; rec.outputs.H = H; rec.outputs.P = P;
        rec.notes.bct_raised = 0;
    catch err
        rec.error = errs(err);
        rec.notes.bct_raised = 1;
    end
    emit(out, outDir, rec);
end
end

function do_misc(out, outDir, q)
gs = cellify(q.graphs);
kv = hex2num(cellstr(q.kvals)); kv = kv(:);
for k = 1:numel(gs)
    g = gs{k};
    n = g.n;
    W = reshape(hex2num(cellstr(g.W)), n, n);
    for t = 1:numel(kv)
        for bd = 0:1
            rec = newrec(sprintf('p207b-kcore-%s-%s-k%d', ifelse(bd, 'bd', 'bu'), g.name, t), 'kcor');
            rec.graph = g.name; rec.n = n; rec.bd = bd;
            rec.outputs.k = kv(t);
            try
                if bd
                    [K, kn, po, pl] = kcore_bd(W, kv(t));
                else
                    [K, kn, po, pl] = kcore_bu(W, kv(t));
                end
                rec.outputs.K = K; rec.outputs.kn = kn; rec.outputs.po = po; rec.outputs.pl = pl;
            catch err
                rec.error = errs(err);
            end
            emit(out, outDir, rec);
        end
    end
end
end

function r = ifelse(c, a, b)
if c, r = a; else, r = b; end
end

function v = ila(ispec, name, opts, n1, n2, n3, n4)
try
    v = kp207d('ilaenv', ispec, name, opts, n1, n2, n3, n4);
catch
    v = NaN;
end
end

function v = ipq(ispec, name, opts, n, ilo, ihi, lwork)
try
    v = kp207d('iparmq', ispec, name, opts, n, ilo, ihi, lwork);
catch
    v = NaN;
end
end

function s = errs(err)
s = struct('identifier', err.identifier, 'message', err.message);
end

function s = errtxt(err)
s = [err.identifier ': ' err.message];
end

function c = cellify(s)
if isempty(s), c = {}; elseif iscell(s), c = s(:)'; else, c = num2cell(s(:)'); end
end

function rec = newrec(caseId, part)
rec = struct('case', caseId, 'part', part, 'outputs', struct(), 'notes', struct());
end

function emit(out, outDir, rec)
f = fieldnames(rec.outputs);
o2 = struct();
for i = 1:numel(f)
    v = rec.outputs.(f{i});
    if ischar(v) || isstruct(v), continue, end
    if isnumeric(v) && ~isreal(v)
        o2.([f{i} '_re']) = encode(real(v), outDir, rec.case, [f{i} '_re']);
        o2.([f{i} '_im']) = encode(imag(v), outDir, rec.case, [f{i} '_im']);
    else
        o2.(f{i}) = encode(v, outDir, rec.case, f{i});
    end
end
rec.outputs = o2;
fid = fopen(out, 'a');
fprintf(fid, '%s\n', jsonencode(rec));
fclose(fid);
end

function s = encode(v, outDir, caseId, fld)
v = double(v);
if numel(v) > 4096
    name = sprintf('%s__%s.bin', caseId, fld);
    fid = fopen(fullfile(outDir, 'blobs', name), 'w', 'ieee-be');
    fwrite(fid, v(:), 'double');
    fclose(fid);
    s = struct('size', size(v), 'blob', name);
elseif isempty(v)
    s = struct('size', size(v), 'hex', {{}});
else
    s = struct('size', size(v), 'hex', {cellstr(num2hex(v(:)))'});
end
end
