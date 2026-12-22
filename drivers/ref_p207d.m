function ref_p207d(bctDir, gvDir, mexDir, inDir, outDir, logDir, part)
% P2-07d battery (R2026b): inv of a matrix, and the mean first passage time of a graph by BCT 2019-03-03 and by GraphVar 2.03a's wrapper.
% Called once per part: inv1, inv2, inv3 (matrices), mfpt1, mfpt2, mfpt3, mfpt4 (graphs). Input: inDir/p207d_<part>.json (tools/gen_p207d.py).
% Written from the wording of P2-07 section 10 (steps 1 to 12) and from the record format of the battery's preregistration, not from a toolbox file.
%   bctDir   the fetched BCT             gvDir    the fetched GraphVar_2.03a
%   mexDir   holds the kp207d MEX        logDir   a folder outside outDir for started.tsv and timing.tsv
% Writes outDir/p207d_<part>.jsonl, one record per line and case, closed before the next case starts. Arrays of more than 4,096 words go to
% outDir/blobs/<case>__<name>.bin as big-endian binary64, column-major; smaller ones are {size, hex}.
% A record: case, part, n, outputs, texts.
%   part inv    output Z = inv(A), text call
%   part mfpt   outputs R (BCT's function on the graph) and WR (GraphVar's wrapper on the graph), texts bct and gv. The steps on the way are
%               outputs too: rowsum, P, wr and wi (eigenvalues of P transposed), v (the eigenvector of the eigenvalue nearest to 1), M, Z = inv(M)
% A text is a call's captured output, the id of the last warning, and its error (null, or id and msg). An error inside a case is a result.
% For diagnosis only, under names of their own: rcond, norm1_*, lu_*, V, limit, eps, probe_* (MATLAB's LAPACK called by name through kp207d) and the
% texts step_*, rcond, lu and probe. Nothing depends on them. If the MEX is missing, the text probe says so and all else is written.
% A case whose record can't be written whole is filed with the field failed (the reason). The part goes on and ends with an error after its last case.
KINDS = {'inv1', 'mats'; 'inv2', 'mats'; 'inv3', 'mats'; 'mfpt1', 'graphs'; 'mfpt2', 'graphs'; 'mfpt3', 'graphs'; 'mfpt4', 'graphs'};
row = find(strcmp(KINDS(:, 1), part));
if isempty(row), error('ref_p207d:part', 'unknown part %s', part); end
kind = KINDS{row, 2};
for f = {outDir, fullfile(outDir, 'blobs'), logDir}
    if ~isfolder(f{1}), mkdir(f{1}); end
end
if isfolder(mexDir), addpath(mexDir); end
if strcmp(kind, 'graphs')
    addpath(fullfile(gvDir, 'src', 'gui', 'helper'));
    addpath(bctDir);
    must_be_in(bctDir, 'mean_first_passage_time');
    must_be_in(gvDir, 'mean_first_passage_time2');
end
D = struct('out', outDir, 'log', logDir, 'part', part, 'file', fullfile(outDir, ['p207d_' part '.jsonl']), ...
    'roots', {{bctDir, '<BCT>'; gvDir, '<GV>'; mexDir, '<MEX>'; pwd, '<RUN>'}}, 'probe', exist('kp207d', 'file') == 3, 'state', []);
if isfile(D.file), delete(D.file); end
warning('off', 'backtrace');
D.state = warning;
kit = jsondecode(fileread(fullfile(inDir, ['p207d_' part '.json'])));
todo = kit.(kind);
if isempty(todo), error('ref_p207d:empty', 'the kit has nothing for part %s', part); end
failed = 0;
for k = 1:numel(todo)
    c = todo(k);
    mark(D, c);
    t0 = tic;
    try
        if strcmp(kind, 'mats')
            rec = one_matrix(D, c);
        else
            rec = one_graph(D, c);
        end
        emit(D, rec);
    catch err
        failed = failed + 1;
        why = clean(D, sprintf('%s: %s', err.identifier, err.message));
        fprintf('case %s failed: %s\n', c.name, why);
        if strcmp(err.identifier, 'ref_p207d:line'), append(D.file, ''); end          % ends a line that was cut off
        rec = newrec(D, c);
        rec.failed = why;
        emit(D, rec);
    end
    timing(D, c, toc(t0));
end
fprintf('part %s: %d cases, %d not written whole\n', part, numel(todo), failed);
if failed
    error('ref_p207d:failed', '%d of %d cases of part %s could not be written whole (see the field failed)', failed, numel(todo), part);
end
end

function rec = one_matrix(D, c)
A = square(c.A, c.n);
rec = newrec(D, c);
[X, rec.texts.call] = call(D, 1, @() inv(A));
if worked(rec.texts.call), rec.outputs.Z = X{1}; end
% diagnosis
[Y, rec.texts.rcond] = call(D, 1, @() rcond(A));
if worked(rec.texts.rcond), rec.outputs.rcond = Y{1}; end
rec.outputs.norm1_A = norm(A, 1);
if isfield(rec.outputs, 'Z'), rec.outputs.norm1_Z = norm(X{1}, 1); end
[Y, rec.texts.lu] = call(D, 3, @() lu(A, 'vector'));
if worked(rec.texts.lu)
    rec.outputs.lu_L = Y{1};
    rec.outputs.lu_U = Y{2};
    rec.outputs.lu_p = Y{3}(:);
end
rec = probe_inv(D, rec, A);
end

function rec = one_graph(D, c)
n = c.n;
W = square(c.W, n);
rec = newrec(D, c);
[X, rec.texts.bct] = call(D, 1, @() mean_first_passage_time(W));
if worked(rec.texts.bct), rec.outputs.R = X{1}; end
[X, rec.texts.gv] = call(D, 1, @() mean_first_passage_time2(W));
if worked(rec.texts.gv), rec.outputs.WR = X{1}; end
rec = steps(D, rec, W, n);
end

function rec = steps(D, rec, W, n)
% P2-07 section 10.6, steps 1 to 12, on the whole graph (no node deleted). It ends where the calculation ends.
rec.outputs.limit = 10 ^ (-3);
rec.outputs.eps = eps;
d = sum(W, 2);
rec.outputs.rowsum = d;
[X, rec.texts.step_P] = call(D, 1, @() diag(d) \ W);
if ~worked(rec.texts.step_P), return, end
P = X{1};
rec.outputs.P = P;
B = P.';
[X, rec.texts.step_eig] = call(D, 2, @() eig(B));
rec = probe_eig(D, rec, B);
if ~worked(rec.texts.step_eig), return, end
V = X{1};
lam = reshape(diag(X{2}), n, 1);
rec.outputs.wr = real(lam);
rec.outputs.wi = imag(lam);
rec.outputs.V = V;
if n == 0, return, end
a = abs(lam - 1);
K = find(a == min(a));
if numel(K) ~= 1 || a(K) > rec.outputs.limit, return, end
v = real(V(:, K));
rec.outputs.v = v;
w = v ./ sum(v);
M = (eye(n) - P) + w.';
rec.outputs.M = M;
[X, rec.texts.step_Z] = call(D, 1, @() inv(M));
if worked(rec.texts.step_Z), rec.outputs.Z = X{1}; end
rec = probe_inv(D, rec, M);
end

function rec = probe_inv(D, rec, A)
% diagnosis: dgetrf and dgetri, called by name
if ~can_probe(D, A), rec.texts.probe_inv = no_probe(D); return, end
rec.texts.probe_inv = '';
try
    [LU, ip, info] = kp207d('getrf', A);
    rec.outputs.probe_getrf_LU = LU;
    rec.outputs.probe_getrf_ipiv = ip;
    rec.outputs.probe_getrf_info = info;
    if info == 0
        [Ai, info] = kp207d('getri', LU, ip);
        rec.outputs.probe_getri_A = Ai;
        rec.outputs.probe_getri_info = info;
    end
catch err
    rec.texts.probe_inv = clean(D, sprintf('%s: %s', err.identifier, err.message));
end
end

function rec = probe_eig(D, rec, B)
% diagnosis: the stages of the general eigenvalue route, each called by name with its own workspace
if ~can_probe(D, B), rec.texts.probe_eig = no_probe(D); return, end
rec.texts.probe_eig = '';
n = size(B, 1);
try
    [Ab, ilo, ihi, sc, info] = kp207d('gebal', B, 'B');
    rec.outputs.probe_gebal_A = Ab;
    rec.outputs.probe_gebal_scale = sc;
    rec.outputs.probe_gebal_ilohi = [ilo; ihi; info];
    [Ah, tau, info] = kp207d('gehrd', Ab, ilo, ihi);
    rec.outputs.probe_gehrd_A = Ah;
    rec.outputs.probe_gehrd_tau = tau;
    rec.outputs.probe_gehrd_info = info;
    [Q, info] = kp207d('orghr', Ah, tau, ilo, ihi);
    rec.outputs.probe_orghr_Q = Q;
    rec.outputs.probe_orghr_info = info;
    [T, Z, wr, wi, info] = kp207d('hseqr', triu(Ah, -1), Q, ilo, ihi, 'S', 'V');
    rec.outputs.probe_hseqr_T = T;
    rec.outputs.probe_hseqr_Z = Z;
    rec.outputs.probe_hseqr_wr = wr;
    rec.outputs.probe_hseqr_wi = wi;
    rec.outputs.probe_hseqr_info = info;
    if info ~= 0, return, end
    [Y, m, info] = kp207d('trevc', T, Z, 'B');
    rec.outputs.probe_trevc_V = Y;
    rec.outputs.probe_trevc_info = [m; info; n];
    [Y, info] = kp207d('gebak', sc, ilo, ihi, Y, 'R');
    rec.outputs.probe_gebak_V = Y;
    rec.outputs.probe_gebak_info = info;
catch err
    rec.texts.probe_eig = clean(D, sprintf('%s: %s', err.identifier, err.message));
end
end

function yes = can_probe(D, A)
yes = D.probe && size(A, 1) >= 2 && all(isfinite(A(:)));
end

function s = no_probe(D)
if D.probe, s = 'not called: fewer than two rows, or an entry that is not finite'; else, s = 'not called: the MEX is not there'; end
end

function [X, t] = call(D, nout, f)
% one call with its output captured. The warning state and the last warning are the same before every call.
X = cell(1, nout);
err = [];
warning(D.state);
warning('off', 'backtrace');
lastwarn('', '');
txt = evalc('[X, err] = guarded(nout, f);');
[~, id] = lastwarn;
t = struct('out', clean(D, txt), 'warn_id', id, 'err', NaN);          % NaN becomes null in the file
if ~isempty(err)
    t.err = struct('id', err.identifier, 'msg', clean(D, err.message));
end
end

function [X, err] = guarded(nout, f)
% keeps an error as a value, so that the output captured before it isn't lost
X = cell(1, nout);
err = [];
try
    [X{1:nout}] = f();
catch e
    err = e;
end
end

function yes = worked(t)
yes = ~isstruct(t.err);
end

function A = square(words, n)
if numel(words) ~= n * n, error('ref_p207d:input', '%d words for %d rows', numel(words), n); end
if n == 0
    A = zeros(0, 0);
else
    A = reshape(hex2num(cellstr(words)), n, n);
end
end

function must_be_in(folder, name)
p = which(name);
if ~startsWith(p, folder), error('ref_p207d:which', '%s is not the one of the fetched toolbox', name); end
end

function s = clean(D, s)
% no folder of the runner in a record; a relative folder is left alone, because its name could be a word of a message
for k = 1:size(D.roots, 1)
    if startsWith(D.roots{k, 1}, '/'), s = strrep(s, D.roots{k, 1}, D.roots{k, 2}); end
end
end

function mark(D, c)
% part and case, on disk before the case starts
append(fullfile(D.log, 'started.tsv'), sprintf('%s\t%s\t%d', D.part, c.name, c.n));
end

function timing(D, c, secs)
append(fullfile(D.log, 'timing.tsv'), sprintf('%s\t%s\t%d\t%.3f', D.part, c.name, c.n, secs));
end

function rec = newrec(D, c)
rec = struct('case', c.name, 'part', D.part, 'n', c.n, 'outputs', struct(), 'texts', struct());
end

function emit(D, rec)
% the blobs first, then the whole line at once
names = fieldnames(rec.outputs);
o = struct();
for k = 1:numel(names)
    v = rec.outputs.(names{k});
    if isreal(v)
        o.(names{k}) = enc(D, v, sprintf('%s__%s.bin', rec.case, names{k}));
    else
        o.([names{k} '_re']) = enc(D, real(v), sprintf('%s__%s_re.bin', rec.case, names{k}));
        o.([names{k} '_im']) = enc(D, imag(v), sprintf('%s__%s_im.bin', rec.case, names{k}));
    end
end
rec.outputs = o;
append(D.file, jsonencode(rec));
end

function s = enc(D, v, blob)
% size and words; more than 4,096 words go to a file
v = double(v);
if numel(v) > 4096
    fid = fopen(fullfile(D.out, 'blobs', blob), 'w', 'ieee-be');
    if fid < 0, error('ref_p207d:write', 'cannot open the file for %s', blob); end
    count = fwrite(fid, v(:), 'double');
    bad = fclose(fid);
    if bad || count ~= numel(v), error('ref_p207d:write', '%s is not whole: %d of %d words', blob, count, numel(v)); end
    s = struct('size', size(v), 'blob', blob);
elseif isempty(v)
    s = struct('size', size(v), 'hex', {{}});
else
    s = struct('size', size(v), 'hex', {cellstr(num2hex(v(:)))'});
end
end

function append(file, line)
% one line, in UTF-8, closed before the next one
fid = fopen(file, 'a', 'n', 'UTF-8');
if fid < 0, error('ref_p207d:write', 'cannot open an output file'); end
words = unicode2native([line newline], 'UTF-8');
count = fwrite(fid, words, 'uint8');
bad = fclose(fid);
if bad || count ~= numel(words), error('ref_p207d:line', 'a line was not written whole'); end
end
