function ref_p209(bctDir, gvDir, inDir, outDir, part)
% P2-09 battery (R2026b): search information and diffusion efficiency. Inputs: inDir/p209_<part>.json and .bin (tools/gen_p209.py).
% Writes outDir/p209_<part>.jsonl, one JSON record per line. Arrays of more than 4,096 words go to outDir/blobs as
% big-endian binary64 files; smaller ones are {size, hex}. Complex outputs are split into <name>_re and <name>_im.
% BCT 2019-03-03 is first on the path. GraphVar 2.03a is fetched at run time (never committed); the driver calls its own
% search_information_adapted and diffusion helpers by name and contains no copy of them. The trace in tr_si is written from the
% P2-09 spec's description (steps T, Floyd, walk, memory-adjusted steps), not from GraphVar's file.
%   si    GraphVar's search_information_adapted on every graph, with the driver's trace of the same steps (SI words must be equal;
%         the part fails at its end if one case differs) and the trace's step products PR
%   sym   the signed symmetry sum and the exact tests, on the whole and on the reduced matrix, for every graph
%   bs    diag(sum(B, 2)) \ B on the reduced matrix B (with A ./ d and A .* (1 ./ d) beside it), and its warning
%   fl    distance_wei_floyd(B, 'inv') with its three outputs, and the walk counts (BCT's hops-limited walk against the walk to j)
%   lg2   log2 of long vectors (and its negation), in vector, row, scalar-loop and matrix forms
%   prod  prod of row vectors (and of the same vectors as columns)
%   str   the random stream before and after one call of the helper
%   df    diffusion efficiency helpers and mean_first_passage_time, documentation only
%   edge  the path and release record of this run
% Every case is wrapped in try/catch: an error is recorded in the case's record and the part goes on.
gvHelp = fullfile(gvDir, 'src', 'gui', 'helper');
addpath(gvHelp);
addpath(bctDir);
if ~isfolder(outDir), mkdir(outDir); end
if ~isfolder(fullfile(outDir, 'blobs')), mkdir(fullfile(outDir, 'blobs')); end
out = fullfile(outDir, ['p209_' part '.jsonl']);
if isfile(out), delete(out); end
warning('off', 'backtrace');
switch part
    case 'si', do_si(out, outDir, inDir);
    case 'sym', do_sym(out, outDir, inDir);
    case 'bs', do_bs(out, outDir, inDir);
    case 'fl', do_fl(out, outDir, inDir);
    case 'lg2', do_lg2(out, outDir, inDir);
    case 'prod', do_prod(out, outDir, inDir);
    case 'str', do_str(out, outDir, inDir);
    case 'df', do_df(out, outDir, inDir);
    case 'edge', do_edge(out, outDir, inDir);
    otherwise, error('ref_p209:part', 'unknown part %s', part);
end
end

function X = readwords(f)
% the file holds raw 64-bit patterns, big-endian; read them as integers and reinterpret, so no NaN payload or signed zero changes
fid = fopen(f, 'r', 'ieee-be');
if fid < 0, error('ref_p209:open', 'cannot open %s', f); end
u = fread(fid, Inf, '*uint64');
fclose(fid);
X = typecast(u, 'double');
X = X(:);
end

function cs = load_cases(inDir)
% the named graphs of p209_si.json, then the exhaustive ones (rule in tools/gen_p209.py): for n = 2, 3, 4 and every mask m,
% A(i,j) = 1 where bit k of m is set, k numbering the off-diagonal positions in column-major order
q = jsondecode(fileread(fullfile(inDir, 'p209_si.json')));
X = readwords(fullfile(inDir, 'p209_si.bin'));
named = cellify(q.cases);
cs = cell(1, 0);
for k = 1:numel(named)
    c = named{k};
    n = c.n;
    if n == 0
        A = zeros(0, 0);
    else
        A = reshape(X(c.off + (1:n*n)), n, n);
    end
    cs{end+1} = struct('name', c.name, 'family', c.family, 'n', n, 'A', A); %#ok<AGROW>
end
ex = q.exhaustive(:)';
for en = ex
    idx = find(~eye(en));
    nb = en * (en - 1);
    for m = 0:(2^nb - 1)
        A = zeros(en, en);
        A(idx(bitget(m, 1:nb) == 1)) = 1;
        cs{end+1} = struct('name', sprintf('ex%d-%d', en, m), 'family', sprintf('ex%d', en), 'n', en, 'A', A); %#ok<AGROW>
    end
end
end

function B = reduce_adj(A)
% rows and columns whose row sum is 0 are removed together (the row sums are those of the whole matrix)
keep = find(sum(A, 2) ~= 0);
B = A(keep, keep);
end

function s = sgnsum(M)
% the sum of every entry of triu(M,1) + triu(M,1)' - M
s = sum(sum(triu(M, 1) + triu(M, 1)' - M));
end

% ------------------------------------------------------------------------------------------------ si
function [SIf, PR, info] = tr_si(A)
n0 = size(A, 1);
keep = find(sum(A, 2) ~= 0);
B = A(keep, keep);
N = size(B, 1);
S = sgnsum(B);
sym = S < eps;
info = struct('N', N, 'sym', sym, 'S', S);
T = diag(sum(B, 2)) \ B;
[~, hops, Pm] = distance_wei_floyd(B, 'inv');
SIr = zeros(N, N);
SIr(eye(N) > 0) = NaN;
PR = nan(N, N);
for i = 1:N
    for j = 1:N
        if (j > i && sym) || (~sym && i ~= j)
            path = retrieve_shortest_path(i, j, hops, Pm);
            lp = length(path);
            if isempty(path)
                SIr(i, j) = Inf;
                if sym
                    SIr(j, i) = Inf;
                end
            else
                ff = nan(1, lp - 1);
                ff(1) = T(path(1), path(2));
                for z = 2:lp-1
                    ff(z) = T(path(z), path(z+1)) / (1 - T(path(z-1), path(z)));
                end
                pf = prod(ff);
                PR(i, j) = pf;
                SIr(i, j) = -log2(pf);
                if sym
                    bk = nan(1, lp - 1);
                    bk(lp-1) = T(path(lp), path(lp-1));
                    for z = 2:lp-1
                        bk(lp-z) = T(path(lp-z+1), path(lp-z)) / (1 - T(path(lp-z+2), path(lp-z+1)));
                    end
                    pb = prod(bk);
                    PR(j, i) = pb;
                    SIr(j, i) = -log2(pb);
                end
            end
        end
    end
end
SIf = nan(n0, n0);
SIf(keep, keep) = SIr;
end

function do_si(out, outDir, inDir)
cs = load_cases(inDir);
nbad = 0;
nerr = 0;
for k = 1:numel(cs)
    c = cs{k};
    rec = newrec(['p209-si-' c.name], 'si');
    rec.n = c.n;
    rec.family = c.family;
    A = c.A;
    herr = false; terr = false; hid = ''; tid = '';
    SI = [];
    lastwarn('', '');
    try
        SI = search_information_adapted(A);
        rec.outputs.SI = SI;
    catch err
        herr = true; hid = err.identifier;
        rec.error = errs(err);
    end
    [wm, wid] = lastwarn;
    rec.notes.warn_msg = wm;
    rec.notes.warn_id = wid;
    SIt = [];
    try
        [SIt, PR, info] = tr_si(A);
        rec.outputs.PR = PR;
        rec.outputs.S = info.S;
        rec.notes.N = info.N;
        rec.notes.sym = double(info.sym);
    catch err
        terr = true; tid = err.identifier;
        rec.notes.trace_error = [err.identifier ': ' err.message];
    end
    eqv = false;
    try
        if ~herr && ~terr
            eqv = isequal(size(SI), size(SIt)) && isequal(typecast(SI(:), 'uint64'), typecast(SIt(:), 'uint64'));
        elseif herr && terr
            eqv = strcmp(hid, tid);
        end
    catch err
        rec.notes.compare_error = [err.identifier ': ' err.message];
    end
    rec.notes.trace_equal = double(eqv);
    if ~eqv, nbad = nbad + 1; end
    if herr, nerr = nerr + 1; end
    emit(out, outDir, rec);
end
rec = newrec('p209-si-summary', 'si');
rec.notes.cases = numel(cs);
rec.notes.trace_differs = nbad;
rec.notes.helper_errors = nerr;
emit(out, outDir, rec);
if nbad > 0
    error('ref_p209:trace', 'the spec trace differs from the helper on %d of %d cases', nbad, numel(cs));
end
end

% ------------------------------------------------------------------------------------------------ sym
function do_sym(out, outDir, inDir)
cs = load_cases(inDir);
for k = 1:numel(cs)
    c = cs{k};
    A = c.A;
    B = reduce_adj(A);
    rec = newrec(['p209-sym-' c.name], 'sym');
    rec.n = c.n;
    rec.family = c.family;
    try
        sr = sgnsum(B);
        sf = sgnsum(A);
        rec.outputs.S_red = sr;
        rec.outputs.S_full = sf;
        rec.notes.signed_red = double(sr < eps);
        rec.notes.signed_full = double(sf < eps);
        rec.notes.exact_red = double(isequal(B, B.'));
        rec.notes.exact_full = double(isequal(A, A.'));
    catch err
        rec.error = errs(err);
    end
    try
        rec.notes.issym_red = double(issymmetric(B));
    catch err
        rec.notes.issym_error = [err.identifier ': ' err.message];
    end
    emit(out, outDir, rec);
end
end

% ------------------------------------------------------------------------------------------------ bs
function do_bs(out, outDir, inDir)
cs = load_cases(inDir);
for k = 1:numel(cs)
    c = cs{k};
    B = reduce_adj(c.A);
    N = size(B, 1);
    rec = newrec(['p209-bs-' c.name], 'bs');
    rec.n = c.n;
    rec.N = N;
    rec.family = c.family;
    d = sum(B, 2);
    rec.outputs.d = d;
    lastwarn('', '');
    try
        rec.outputs.T = diag(d) \ B;
    catch err
        rec.error = errs(err);
    end
    [wm, wid] = lastwarn;
    rec.notes.warn_msg = wm;
    rec.notes.warn_id = wid;
    if N < 129
        try
            rec.outputs.rdiv = B ./ d;
            rec.outputs.rmul = B .* (1 ./ d);
        catch err
            rec.notes.elementwise_error = [err.identifier ': ' err.message];
        end
    end
    emit(out, outDir, rec);
end
end

% ------------------------------------------------------------------------------------------------ fl
function [p, ok] = walkj(i, j, Pm, n)
% walk the next-node matrix until it reaches j, at most n - 1 steps (P2-03 section 3)
p = i;
cur = i;
steps = 0;
while cur ~= j && steps < n - 1
    cur = Pm(cur, j);
    steps = steps + 1;
    if cur == 0
        break
    end
    p(end+1) = cur; %#ok<AGROW>
end
ok = (cur == j);
end

function do_fl(out, outDir, inDir)
cs = load_cases(inDir);
for k = 1:numel(cs)
    c = cs{k};
    B = reduce_adj(c.A);
    N = size(B, 1);
    rec = newrec(['p209-fl-' c.name], 'fl');
    rec.n = c.n;
    rec.N = N;
    rec.family = c.family;
    ok = false;
    try
        [SPL, hops, Pm] = distance_wei_floyd(B, 'inv');
        rec.outputs.SPL = SPL;
        rec.outputs.hops = hops;
        rec.outputs.Pm = Pm;
        ok = true;
    catch err
        rec.error = errs(err);
    end
    if ok
        npair = 0; nopath = 0; nbad = 0; ndiff = 0; nfail = 0;
        firstbad = ''; firstdiff = ''; firstfail = '';
        for i = 1:N
            for j = 1:N
                if i == j, continue, end
                npair = npair + 1;
                if hops(i, j) == 0
                    nopath = nopath + 1;
                    continue
                end
                [pw, okw] = walkj(i, j, Pm, N);
                if ~okw
                    nfail = nfail + 1;
                    if isempty(firstfail), firstfail = sprintf('%d-%d', i, j); end
                end
                try
                    pb = retrieve_shortest_path(i, j, hops, Pm);
                    if okw
                        if ~(numel(pb) == numel(pw) && all(pb(:).' == pw(:).'))
                            ndiff = ndiff + 1;
                            if isempty(firstdiff), firstdiff = sprintf('%d-%d', i, j); end
                        end
                    end
                catch err
                    nbad = nbad + 1;
                    if isempty(firstbad), firstbad = sprintf('%d-%d %s', i, j, err.identifier); end
                end
            end
        end
        rec.notes.pairs = npair;
        rec.notes.nopath = nopath;
        rec.notes.bct_walk_errors = nbad;
        rec.notes.bct_walk_first_error = firstbad;
        rec.notes.walks_differ = ndiff;
        rec.notes.walks_differ_first = firstdiff;
        rec.notes.walkj_not_reached = nfail;
        rec.notes.walkj_not_reached_first = firstfail;
    end
    emit(out, outDir, rec);
end
end

% ------------------------------------------------------------------------------------------------ lg2, prod
function do_lg2(out, outDir, inDir)
q = jsondecode(fileread(fullfile(inDir, 'p209_lg2.json')));
X = readwords(fullfile(inDir, 'p209_lg2.bin'));
ss = cellify(q.sets);
allx = zeros(0, 1);
ally = zeros(0, 1);
for k = 1:numel(ss)
    s = ss{k};
    rec = newrec(['p209-lg2-' s.name], 'lg2');
    rec.n = s.len;
    try
        x = X(s.off + (1:s.len));
        y = log2(x);
        rec.outputs.y = y;
        rec.outputs.ny = -y;
        nl = min(s.len, 20000);
        if isreal(y)
            yr = log2(x.');
            rec.notes.row_equal = double(isequal(typecast(y, 'uint64'), typecast(yr(:), 'uint64')));
            ys = zeros(nl, 1);
            for i = 1:nl, ys(i) = log2(x(i)); end
            rec.notes.scalar_equal = double(isequal(typecast(y(1:nl), 'uint64'), typecast(ys, 'uint64')));
            rec.notes.scalar_n = nl;
            mm = floor(s.len / 100) * 100;
            if mm > 0
                ym = log2(reshape(x(1:mm), 100, []));
                rec.notes.matrix_equal = double(isequal(typecast(y(1:mm), 'uint64'), typecast(ym(:), 'uint64')));
            end
            allx = [allx; x]; %#ok<AGROW>
            ally = [ally; y]; %#ok<AGROW>
        else
            ys = complex(zeros(nl, 1));
            for i = 1:nl, ys(i) = log2(x(i)); end
            rec.outputs.ys = ys;
            rec.notes.complex = 1;
        end
    catch err
        rec.error = errs(err);
    end
    emit(out, outDir, rec);
end
rec = newrec('p209-lg2-all', 'lg2');
try
    ya = log2(allx);
    rec.notes.n_all = numel(allx);
    rec.notes.all_equal = double(isequal(typecast(ya, 'uint64'), typecast(ally, 'uint64')));
catch err
    rec.error = errs(err);
end
emit(out, outDir, rec);
end

function do_prod(out, outDir, inDir)
q = jsondecode(fileread(fullfile(inDir, 'p209_prod.json')));
X = readwords(fullfile(inDir, 'p209_prod.bin'));
vs = cellify(q.vectors);
for k = 1:numel(vs)
    v = vs{k};
    rec = newrec(['p209-prod-' v.name], 'prod');
    rec.n = v.len;
    rec.kind = v.kind;
    try
        x = X(v.off + (1:v.len));
        r = prod(x.');
        cc = prod(x);
        rec.outputs.p = r;
        rec.notes.col_equal = double(isequal(typecast(r, 'uint64'), typecast(cc, 'uint64')));
    catch err
        rec.error = errs(err);
    end
    emit(out, outDir, rec);
end
end

% ------------------------------------------------------------------------------------------------ str
function do_str(out, outDir, inDir)
q = jsondecode(fileread(fullfile(inDir, 'p209_si.json')));
names = cellify(q.str_cases);
cs = load_cases(inDir);
allnames = cell(1, numel(cs));
for k = 1:numel(cs), allnames{k} = cs{k}.name; end
for k = 1:numel(names)
    idx = find(strcmp(allnames, names{k}), 1);
    rec = newrec(['p209-str-' names{k}], 'str');
    if isempty(idx)
        rec.error = struct('identifier', 'ref_p209:name', 'message', names{k});
        emit(out, outDir, rec);
        continue
    end
    A = cs{idx}.A;
    rec.n = size(A, 1);
    try
        rng(20261218, 'twister');
        s0 = rng;
        SI = search_information_adapted(A); %#ok<NASGU>
        s1 = rng;
        rec.notes.state_same = double(isequal(s0, s1));
        rec.notes.type_after = s1.Type;
        r = rand(1, 3);
        rng(20261218, 'twister');
        rc = rand(1, 3);
        rec.outputs.after = r;
        rec.outputs.control = rc;
        rec.notes.after_equal = double(isequal(typecast(r, 'uint64'), typecast(rc, 'uint64')));
    catch err
        rec.error = errs(err);
    end
    emit(out, outDir, rec);
end
end

% ------------------------------------------------------------------------------------------------ df (documentation only)
function do_df(out, outDir, inDir)
q = jsondecode(fileread(fullfile(inDir, 'p209_df.json')));
X = readwords(fullfile(inDir, 'p209_df.bin'));
cs = cellify(q.cases);
for k = 1:numel(cs)
    c = cs{k};
    n = c.n;
    if n == 0
        A = zeros(0, 0);
    else
        A = reshape(X(c.off + (1:n*n)), n, n);
    end
    rec = newrec(['p209-df-' c.name], 'df');
    rec.n = n;
    rec.type = c.type;
    lastwarn('', '');
    try
        rec.outputs.E = diffusion_efficiency_adapted_E(A);
    catch err
        rec.notes.E_error = [err.identifier ': ' err.message];
    end
    [wm, wid] = lastwarn;
    rec.notes.E_warn_msg = wm;
    rec.notes.E_warn_id = wid;
    lastwarn('', '');
    try
        rec.outputs.GE = diffusion_efficiency_adapted_GE(A);
    catch err
        rec.notes.GE_error = [err.identifier ': ' err.message];
    end
    [wm, wid] = lastwarn;
    rec.notes.GE_warn_msg = wm;
    rec.notes.GE_warn_id = wid;
    lastwarn('', '');
    try
        B = reduce_adj(A);
        rec.outputs.mfpt = mean_first_passage_time(B);
    catch err
        rec.notes.mfpt_error = [err.identifier ': ' err.message];
    end
    [wm, wid] = lastwarn;
    rec.notes.mfpt_warn_msg = wm;
    rec.notes.mfpt_warn_id = wid;
    emit(out, outDir, rec);
end
end

% ------------------------------------------------------------------------------------------------ edge
function do_edge(out, outDir, inDir)
rec = newrec('p209-env', 'env');
rec.notes.version = version;
rec.notes.lapack = version('-lapack');
rec.notes.blas = version('-blas');
rec.notes.which_search_information_adapted = which('search_information_adapted');
rec.notes.which_diffusion_E = which('diffusion_efficiency_adapted_E');
rec.notes.which_diffusion_GE = which('diffusion_efficiency_adapted_GE');
rec.notes.which_distance_wei_floyd = which('distance_wei_floyd');
rec.notes.which_retrieve_shortest_path = which('retrieve_shortest_path');
rec.notes.which_mean_first_passage_time = which('mean_first_passage_time');
rec.notes.which_log2 = which('log2');
rec.notes.which_prod = which('prod');
rec.outputs.eps = eps;
cs = load_cases(inDir);
rec.notes.cases_total = numel(cs);
emit(out, outDir, rec);
end

% ------------------------------------------------------------------------------------------------ helpers
function s = errs(err)
s = struct('identifier', err.identifier, 'message', err.message);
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
