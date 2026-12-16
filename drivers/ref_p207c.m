function ref_p207c(bctDir, gvDir, inDir, outDir, part)
% P2-07 battery C (R2026b): what battery B left open. Inputs: inDir/p207c_<part>.json and .bin (tools/gen_p207c.py).
% Writes outDir/p207c_<part>.jsonl, one JSON record per line. Arrays of more than 4,096 words go to outDir/blobs as
% big-endian binary64 files; smaller ones are {size, hex}. Complex outputs are split into <name>_re and <name>_im.
% No MEX file is built or used: every part is plain MATLAB. BCT 2019-03-03 is first on the path.
%   mld   diag(d) \ A at n >= 11 with zero, NaN, Inf and extreme entries in d and in A, realistic zero-row-sum graphs,
%         non-square right-hand sides (recorded only), and sum(W, 2) with minus-zero rows
%   expx  exp() of long vectors (496,592 words in six sets), in vector, row, scalar-loop, matrix and one-long-vector forms
%   lgx   log() of long vectors (377,807 words in seven sets), the same forms; negative reals give complex words (record only)
%   sg    subgraph_centrality (BCT) on graphs whose top eigenvalue overflows exp, so a zero entry of V.^2 meets +Inf
%   edge  kcore_bu / kcore_bd on a 0x0 and a 1x1 graph; the path and release record of this run
% Every case is wrapped in try/catch: an error is recorded in the case's record and the part goes on.
gvHelp = fullfile(gvDir, 'src', 'gui', 'helper');
addpath(gvHelp);
addpath(bctDir);
if ~isfolder(outDir), mkdir(outDir); end
if ~isfolder(fullfile(outDir, 'blobs')), mkdir(fullfile(outDir, 'blobs')); end
out = fullfile(outDir, ['p207c_' part '.jsonl']);
if isfile(out), delete(out); end
switch part
    case 'mld', do_mld(out, outDir, inDir);
    case 'expx', do_vec(out, outDir, inDir, 'expx', @exp);
    case 'lgx', do_vec(out, outDir, inDir, 'lgx', @log);
    case 'sg', do_sg(out, outDir, inDir);
    case 'edge', do_edge(out, outDir);
    otherwise, error('ref_p207c:part', 'unknown part %s', part);
end
end

function X = readwords(f)
% the file holds raw 64-bit patterns, big-endian; read them as integers and reinterpret, so no NaN payload or signed zero changes
fid = fopen(f, 'r', 'ieee-be');
if fid < 0, error('ref_p207c:open', 'cannot open %s', f); end
u = fread(fid, Inf, '*uint64');
fclose(fid);
X = typecast(u, 'double');
X = X(:);
end

function do_mld(out, outDir, inDir)
q = jsondecode(fileread(fullfile(inDir, 'p207c_mld.json')));
X = readwords(fullfile(inDir, 'p207c_mld.bin'));
cs = cellify(q.cases);
for k = 1:numel(cs)
    c = cs{k};
    n = c.n; m = c.m;
    rec = newrec(c.case, 'mld');
    rec.n = n; rec.m = m;
    try
        if strcmp(c.kind, 'rowsum')
            W = reshape(X(c.a_off + (1:n*m)), n, m);
            rec.outputs.rowsum = sum(W, 2);
            r = zeros(3, 1);
            for i = 1:3, r(i) = sum(W(i, :)); end
            rec.outputs.rowvec_sums = r;
        else
            d = X(c.d_off + (1:n));
            A = reshape(X(c.a_off + (1:n*m)), n, m);
            lastwarn('', '');
            rec.outputs.mldiv = diag(d) \ A;
            [wm, wid] = lastwarn;
            rec.notes.warn_msg = wm; rec.notes.warn_id = wid;
            if n < 129
                rec.outputs.rdiv = A ./ d;
                rec.outputs.rmul = A .* (1 ./ d);
            end
        end
    catch err
        rec.error = errs(err);
    end
    emit(out, outDir, rec);
end
end

function do_vec(out, outDir, inDir, part, f)
q = jsondecode(fileread(fullfile(inDir, ['p207c_' part '.json'])));
X = readwords(fullfile(inDir, ['p207c_' part '.bin']));
ss = cellify(q.sets);
allx = zeros(0, 1);
ally = zeros(0, 1);
allreal = true;
for k = 1:numel(ss)
    s = ss{k};
    rec = newrec(['p207c-' part '-' s.name], part);
    rec.n = s.len;
    try
        x = X(s.off + (1:s.len));
        y = f(x);
        rec.outputs.y = y;
        nl = min(s.len, 20000);
        if isreal(y)
            yr = f(x.');
            rec.notes.row_equal = double(isequal(typecast(y, 'uint64'), typecast(yr(:), 'uint64')));
            ys = zeros(nl, 1);
            for i = 1:nl, ys(i) = f(x(i)); end
            rec.notes.scalar_equal = double(isequal(typecast(y(1:nl), 'uint64'), typecast(ys, 'uint64')));
            rec.notes.scalar_n = nl;
            mm = floor(s.len / 100) * 100;
            if mm > 0
                ym = f(reshape(x(1:mm), 100, []));
                rec.notes.matrix_equal = double(isequal(typecast(y(1:mm), 'uint64'), typecast(ym(:), 'uint64')));
            end
            allx = [allx; x]; %#ok<AGROW>
            ally = [ally; y]; %#ok<AGROW>
        else
            allreal = false;
            ys = complex(zeros(nl, 1));
            for i = 1:nl, ys(i) = f(x(i)); end
            rec.outputs.ys = ys;
            rec.notes.complex = 1;
        end
    catch err
        rec.error = errs(err);
    end
    emit(out, outDir, rec);
end
% every real set at once, as one vector of several hundred thousand words
rec = newrec(['p207c-' part '-all'], part);
try
    ya = f(allx);
    rec.notes.n_all = numel(allx);
    rec.notes.all_equal = double(isequal(typecast(ya, 'uint64'), typecast(ally, 'uint64')));
    rec.notes.all_real_sets = double(allreal);
catch err
    rec.error = errs(err);
end
emit(out, outDir, rec);
end

function do_sg(out, outDir, inDir)
q = jsondecode(fileread(fullfile(inDir, 'p207c_sg.json')));
X = readwords(fullfile(inDir, 'p207c_sg.bin'));
gs = cellify(q.graphs);
for k = 1:numel(gs)
    g = gs{k};
    n = g.n;
    W = reshape(X(g.w_off + (1:n*n)), n, n);
    rec = newrec(['p207c-' g.name], 'sg');
    rec.n = n;
    lastwarn('', '');
    cs = [];
    try
        cs = subgraph_centrality(W);
        rec.outputs.cs = cs;
    catch err
        rec.error = errs(err);
    end
    [wm, wid] = lastwarn;
    rec.notes.warn_msg = wm; rec.notes.warn_id = wid;
    try
        [V, L] = eig(W);
        lam = diag(L);
        E = exp(lam);
        pr = (V .^ 2) * E;
        rec.outputs.lam = lam;
        rec.outputs.V = V;
        rec.outputs.E = E;
        rec.outputs.prod = pr;
        if ~isempty(cs)
            rec.notes.cs_equals_real_prod = double(isequal(typecast(cs, 'uint64'), typecast(real(pr), 'uint64')));
        end
        [~, idx] = max(lam);
        rec.notes.top_idx = idx;
        rec.notes.top_zero_words = sum(V(:, idx) == 0);
    catch err
        rec.notes.eig_error = [err.identifier ': ' err.message];
    end
    emit(out, outDir, rec);
end
end

function do_edge(out, outDir)
rec = newrec('p207c-env', 'env');
rec.notes.version = version;
rec.notes.lapack = version('-lapack');
rec.notes.blas = version('-blas');
rec.notes.which_kcore_bu = which('kcore_bu');
rec.notes.which_kcore_bd = which('kcore_bd');
rec.notes.which_subgraph_centrality = which('subgraph_centrality');
rec.notes.which_log = which('log');
rec.notes.which_exp = which('exp');
emit(out, outDir, rec);
kv = [0, 1, 2, NaN];
for bd = 0:1
    for nn = 0:1
        for t = 1:numel(kv)
            W = zeros(nn, nn);
            rec = newrec(sprintf('p207c-kcore-%s-n%d-k%d', ifelse(bd, 'bd', 'bu'), nn, t), 'edge');
            rec.n = nn; rec.bd = bd;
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
