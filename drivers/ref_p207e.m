function ref_p207e(inDir, outDir, part)
% P2-07 battery E (R2026b): where does MATLAB's exp() reduce its argument? Battery C found one word, 3fd62e42fefa39ea (5 ulp below
% 0.5 ln2), where MATLAB reduces by k = 1 and the fdlibm test (high word above 3fd62e42) leaves k = 0. Plain MATLAB, no toolbox, no
% MEX file, no GraphVar or BCT. Inputs: inDir/p207e_win.json and .bin (tools/gen_p207e.py). Writes outDir/p207e_<part>.jsonl, one JSON
% record per line; arrays of more than 4,096 words go to outDir/blobs as big-endian binary64 files, smaller ones are {size, hex}.
%   edge  the release and path record, and the in-driver models' words at a few inputs (a self-test of the models below)
%   bis   in-driver bisection, both signs: finds two consecutive informative words, one that MATLAB reduces and one that it does not
%   grid  grid scans, both signs: one informative word near every grid point of three ranges (monotonicity of the threshold)
%   win   fixed windows (tools/gen_p207e.py): the other reduction boundaries and uniform samples near and above the threshold
% INFORMATIVE word: an input x where the two reductions of fdlibm's algorithm give different words, k = 0 (no reduction) and
% k = +-1 (hi = x -+ ln2HI, lo = +-ln2LO). Only at such words can any exp output tell the two apart (about 7 percent of the words in
% the interval), so the threshold is located to the resolution of informative words: the words between two informative neighbours
% cannot matter for the output. The two models below are the fdlibm arithmetic written out (plain doubles, one rounded operation each).
% Every probed word is recorded: input, MATLAB scalar exp, MATLAB vector exp, class. Class: 1 = equals the k = +-1 model only,
% 0 = equals the k = 0 model only, -1 = equals neither (the models differ), 2 = the models agree and MATLAB equals them (uninformative),
% -2 = the models agree and MATLAB differs. Every part wraps each case in try/catch: an error is recorded and the part goes on.
if ~isfolder(outDir), mkdir(outDir); end
if ~isfolder(fullfile(outDir, 'blobs')), mkdir(fullfile(outDir, 'blobs')); end
out = fullfile(outDir, ['p207e_' part '.jsonl']);
if isfile(out), delete(out); end
switch part
    case 'edge', do_edge(out, outDir);
    case 'bis', do_bis(out, outDir);
    case 'grid', do_grid(out, outDir);
    case 'win', do_win(out, outDir, inDir);
    otherwise, error('ref_p207e:part', 'unknown part %s', part);
end
end

% ---------------------------------------------------------------------------------------------------------------- the models
function y = m_k0(x)
% k = 0 (fdlibm: |x| <= 0.5 ln2 branch), for 2^-28 <= |x|
P1 = 1.66666666666666019037e-01; P2 = -2.77777777770155933842e-03; P3 = 6.61375632143793436117e-05;
P4 = -1.65339022054652515390e-06; P5 = 4.13813679705723846039e-08;
t = x * x;
c = x - t * (P1 + t * (P2 + t * (P3 + t * (P4 + t * P5))));
y = 1.0 - ((x * c) / (c - 2.0) - x);
end

function y = m_k1(x)
% k = +1 for x > 0 and k = -1 for x < 0 (fdlibm: 0.5 ln2 < |x| < 1.5 ln2 branch)
P1 = 1.66666666666666019037e-01; P2 = -2.77777777770155933842e-03; P3 = 6.61375632143793436117e-05;
P4 = -1.65339022054652515390e-06; P5 = 4.13813679705723846039e-08;
LN2HI = 6.93147180369123816490e-01; LN2LO = 1.90821492927058770002e-10;
if x > 0
    hi = x - LN2HI; lo = LN2LO; sc = 2.0;
else
    hi = x + LN2HI; lo = -LN2LO; sc = 0.5;
end
xr = hi - lo;
t = xr * xr;
c = xr - t * (P1 + t * (P2 + t * (P3 + t * (P4 + t * P5))));
y = 1.0 - ((lo - (xr * c) / (2.0 - c)) - hi);
y = y * sc;
end

function [c, y] = classify(x)
% class of one input (see the header) and MATLAB's scalar exp of it
y = exp(x);
u0 = typecast(m_k0(x), 'uint64');
u1 = typecast(m_k1(x), 'uint64');
uy = typecast(y, 'uint64');
if u0 == u1
    if uy == u0, c = 2; else, c = -2; end
elseif uy == u1
    c = 1;
elseif uy == u0
    c = 0;
else
    c = -1;
end
end

function x = word2x(w, sbit)
x = typecast(bitor(w, sbit), 'double');
end

function s = signbit(sg)
if sg == 0, s = uint64(0); else, s = uint64(9223372036854775808); end
end

function [found, q, x, y, c] = scan_up(w0, wmax, S, sbit)
% the first informative word in [w0, wmax) within S words, scanning upwards
found = false; q = w0; x = 0; y = 0; c = 0;
for j = 0:S
    w = w0 + uint64(j);
    if w >= wmax, return, end
    x = word2x(w, sbit);
    [c, y] = classify(x);
    if c == 1 || c == 0 || c == -1
        found = true; q = w; return
    end
end
end

% ---------------------------------------------------------------------------------------------------------------- edge
function do_edge(out, outDir)
rec = newrec('p207e-env', 'env');
rec.notes.version = version;
rec.notes.which_exp = which('exp');
emit(out, outDir, rec);
% the models at the 17 words of battery C's window around 0.5 ln2 and a few others, both signs
cw = uint64(0x3FD62E42FEFA39EF) + uint64(0:16) - uint64(8);      % 3FD62E42FEFA39EF plus -8 to 8
cw = [cw, uint64(0x3FD62E42FEFA39EA)];
for sg = 0:1
    xs = typecast(bitor(cw(:), signbit(sg)), 'double');
    rec = newrec(sprintf('p207e-selftest-%d', sg), 'edge');
    rec.outputs.x = xs;
    n = numel(xs);
    y0 = zeros(n, 1); y1 = zeros(n, 1); ys = zeros(n, 1); cl = zeros(n, 1);
    for i = 1:n
        y0(i) = m_k0(xs(i)); y1(i) = m_k1(xs(i));
        [cl(i), ys(i)] = classify(xs(i));
    end
    rec.outputs.model_k0 = y0; rec.outputs.model_k1 = y1; rec.outputs.exp_scalar = ys; rec.outputs.exp_vector = exp(xs);
    rec.outputs.cls = cl;
    emit(out, outDir, rec);
end
end

% ---------------------------------------------------------------------------------------------------------------- bis
function do_bis(out, outDir)
S = 4096;                       % words scanned from a probe point for an informative one
% candidate anchor positions (magnitude words), ascending; every one is scanned upwards for its first informative word
cand = [uint64(0x3FD5F3E1D17FA9C0), ...      % battery A: the highest positive informative word MATLAB leaves at k = 0
        uint64(0x3FD612280011FF00), ...      % battery A, negative: the highest word left at k = 0
        uint64(0x3FD62E42FEFA39EA), ...      % battery C: MATLAB reduces
        uint64(0x3FD62E42FEFA39EF), ...      % 0.5 ln2
        uint64(0x3FD62E42FFFFFFFF), ...      % the last word below fdlibm's high-word cut
        uint64(0x3FD62E4300000000), ...      % fdlibm's cut: from here fdlibm reduces
        uint64(0x3FD62E4340000000), ...
        uint64(0x3FD62E8000000000), ...
        uint64(0x3FD6400000000000), ...
        uint64(0x3FD8000000000000), ...
        uint64(0x3FDFFFFFFFFFFFF0)];         % just below 0.5
wtop = uint64(0x3FE0000000000000);
for sg = 0:1
    sbit = signbit(sg);
    nm = {'pos', 'neg'};
    rec = newrec(['p207e-bis-' nm{sg + 1}], 'bis');
    try
        % 1. anchors: the first informative word at or above every candidate
        nc = numel(cand);
        qa = zeros(nc, 1); xa = zeros(nc, 1); ca = zeros(nc, 1); fa = zeros(nc, 1); qw = zeros(nc, 1, 'uint64');
        for i = 1:nc
            [f, q, x, ~, c] = scan_up(cand(i), wtop, S, sbit);
            fa(i) = double(f);
            if f
                qw(i) = q; xa(i) = x; ca(i) = c;
            end
        end
        rec.outputs.anchor_found = fa; rec.outputs.anchor_x = xa; rec.outputs.anchor_cls = ca;
        % 2. the bracket: H = the first anchor of class 1 (in order of the word), L = the last anchor of class 0 below it
        iH = 0;
        for i = 1:nc
            if fa(i) == 1 && ca(i) == 1, iH = i; break, end
        end
        iL = 0;
        if iH > 0
            for i = 1:iH - 1
                if fa(i) == 1 && ca(i) == 0, iL = i; end
            end
        end
        rec.notes.anchor_H = iH; rec.notes.anchor_L = iL;
        if iH == 0 || iL == 0
            rec.notes.status = -1;                 % no bracket from the anchors; the grid part and the windows still stand
            emit(out, outDir, rec);
            continue
        end
        L = qw(iL); H = qw(iH);
        % 3. bisection: every probed word is recorded
        cap = 90 * (2 * S + 2);
        px = zeros(cap, 1); pc = zeros(cap, 1); np = 0;
        sx = zeros(100, 1); sy = zeros(100, 1); ns = 0;      % the bracket after every step (x of L, x of H)
        status = 0;
        while H - L > 1 && ns < 90
            mid = bitshift(L + H, -1);
            f = false; q = mid;
            for j = 0:S                                    % upwards from mid, below H
                w = mid + uint64(j);
                if w >= H, break, end
                x = word2x(w, sbit); [c, ~] = classify(x);
                np = np + 1; px(np) = x; pc(np) = c;
                if c == 1 || c == 0 || c == -1, f = true; q = w; break, end
            end
            if ~f                                          % downwards from mid, above L
                for j = 1:S
                    if uint64(j) >= mid - L, break, end
                    w = mid - uint64(j);
                    x = word2x(w, sbit); [c, ~] = classify(x);
                    np = np + 1; px(np) = x; pc(np) = c;
                    if c == 1 || c == 0 || c == -1, f = true; q = w; break, end
                end
            end
            if ~f, status = bitor(status, 4); break, end   % no informative word between L and H within reach: converged
            if c == 1
                H = q;
            else
                L = q;
                if c == -1, status = bitor(status, 2); end % MATLAB equals neither model: the bisection's premise is shaky here
            end
            ns = ns + 1; sx(ns) = word2x(L, sbit); sy(ns) = word2x(H, sbit);
        end
        if H - L <= 1, status = bitor(status, 8); end      % L and H are consecutive words
        px = px(1:np); pc = pc(1:np);
        rec.outputs.probe_x = px; rec.outputs.probe_cls = pc;
        rec.outputs.probe_y = scalar_exp(px); rec.outputs.probe_yv = exp(px);
        rec.outputs.step_L = sx(1:ns); rec.outputs.step_H = sy(1:ns);
        rec.outputs.final_L = word2x(L, sbit); rec.outputs.final_H = word2x(H, sbit);
        rec.notes.status = status; rec.notes.steps = ns; rec.notes.probes = np;
        rec.notes.gap_words = double(H - L);
        % 4. every word near the bracket, class by class (a vector call and a scalar loop of each)
        if H - L <= 65536
            w0 = L - uint64(256); nw = double(H - L) + 513;
            ws = w0 + uint64((0:nw - 1)');
        else
            ws = [L - uint64(1024) + uint64((0:2048)'); H - uint64(1024) + uint64((0:2048)')];
        end
        xd = typecast(bitor(ws, sbit), 'double');
        cd = zeros(numel(xd), 1);
        for i = 1:numel(xd), [cd(i), ~] = classify(xd(i)); end
        rec.outputs.dense_x = xd; rec.outputs.dense_cls = cd;
        rec.outputs.dense_y = scalar_exp(xd); rec.outputs.dense_yv = exp(xd);
    catch err
        rec.error = errs(err);
    end
    emit(out, outDir, rec);
end
end

function ys = scalar_exp(xs)
ys = zeros(numel(xs), 1);
for i = 1:numel(xs), ys(i) = exp(xs(i)); end
end

% ---------------------------------------------------------------------------------------------------------------- grid
function do_grid(out, outDir)
S = 4096;
% ranges of magnitude words: [lo, hi, number of points, name]
rg = {uint64(0x3FD0000000000000), uint64(0x3FD8000000000000), 16384, 'wide'; ...     % 0.25 to 0.375
      uint64(0x3FD5F3E1D17FA9C0), uint64(0x3FD62E4300000000), 8192, 'fine'; ...
      uint64(0x3FD62E4300000000), uint64(0x3FD6300000000000), 2048, 'above'};
for sg = 0:1
    sbit = signbit(sg);
    nm = {'pos', 'neg'};
    for r = 1:size(rg, 1)
        lo = rg{r, 1}; hi = rg{r, 2}; G = rg{r, 3};
        rec = newrec(['p207e-grid-' rg{r, 4} '-' nm{sg + 1}], 'grid');
        try
            step = idivide(hi - lo, uint64(G + 1));
            gx = zeros(G, 1); gc = zeros(G, 1); gf = zeros(G, 1);
            for g = 1:G
                w0 = lo + step * uint64(g);
                [f, ~, x, ~, c] = scan_up(w0, hi, S, sbit);
                gf(g) = double(f);
                if f, gx(g) = x; gc(g) = c; else, gx(g) = word2x(w0, sbit); gc(g) = 9; end
            end
            rec.outputs.x = gx; rec.outputs.cls = gc; rec.outputs.found = gf;
            rec.outputs.y = scalar_exp(gx); rec.outputs.yv = exp(gx);
        catch err
            rec.error = errs(err);
        end
        emit(out, outDir, rec);
    end
end
end

% ---------------------------------------------------------------------------------------------------------------- win
function X = readwords(f)
fid = fopen(f, 'r', 'ieee-be');
if fid < 0, error('ref_p207e:open', 'cannot open %s', f); end
u = fread(fid, Inf, '*uint64');
fclose(fid);
X = typecast(u, 'double');
X = X(:);
end

function do_win(out, outDir, inDir)
q = jsondecode(fileread(fullfile(inDir, 'p207e_win.json')));
X = readwords(fullfile(inDir, 'p207e_win.bin'));
ss = cellify(q.sets);
for k = 1:numel(ss)
    s = ss{k};
    rec = newrec(['p207e-win-' s.name], 'win');
    rec.n = s.len;
    try
        x = X(s.off + (1:s.len));
        y = exp(x);
        rec.outputs.y = y;
        ys = scalar_exp(x);
        rec.notes.scalar_equal = double(isequal(typecast(y, 'uint64'), typecast(ys, 'uint64')));
        yr = exp(x.');
        rec.notes.row_equal = double(isequal(typecast(y, 'uint64'), typecast(yr(:), 'uint64')));
        mm = floor(s.len / 100) * 100;
        if mm > 0
            ym = exp(reshape(x(1:mm), 100, []));
            rec.notes.matrix_equal = double(isequal(typecast(y(1:mm), 'uint64'), typecast(ym(:), 'uint64')));
        end
        if ~rec.notes.scalar_equal
            rec.outputs.ys = ys;
        end
    catch err
        rec.error = errs(err);
    end
    emit(out, outDir, rec);
end
end

% ---------------------------------------------------------------------------------------------------------------- helpers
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
    o2.(f{i}) = encode(v, outDir, rec.case, f{i});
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
