function ref_p207a(bctDir, gvDir, inDir, outDir, part)
% P2-07 battery A (R2026b). Inputs: inDir/p207a_<part>.json (tools/gen_p207a.py). Writes outDir/p207a_<part>.jsonl,
% one JSON record per line (every numeric output as {size, hex}; errors as {identifier, message}).
% BCT 2019-03-03 is first on the path; GraphVar's own helpers (src/gui/helper) are on it too; GraphVar's bundled BCT copy
% (src/ext/BCT) is added in front only for the calls that say so (v_gv).
%   env    version; which() and exist() of every function below under both path orders; the three route-efficiency menu names
%          called the way CalcVars calls a menu name (eval of 'name(VPData{1})')
%   eig    eigenvector_centrality_und and subgraph_centrality (BCT 2019 and, for eigenvector, GraphVar's copy), with every
%          intermediate: eig's d = diag(D), idx = first maximum, V(:,idx), V.^2, exp(d), the product; asym = the same two
%          functions on asymmetric matrices
%   expv   exp of vectors (column, row, scalar loop, length sweep) and x.^2 against x.*x
%   small  strengths_und, kcore_bu / kcore_bd, gtom (also GraphVar's gtom2 wrapper)
%   flow   flow_coef_bd (three outputs) and GraphVar's two wrappers
%   flo    distance_wei_floyd (three transforms) and retrieve_shortest_path
%   rout   rout_efficiency (three outputs) and GraphVar's three rout_ helpers
%   big    eigenvector_centrality_und at n = 1000 (eigs): twice with different seeds, against the dense eig
src = fullfile(gvDir, 'src');
gvBCT = fullfile(src, 'ext', 'BCT');
gvHelp = fullfile(src, 'gui', 'helper');
addpath(gvHelp);
addpath(bctDir);
if ~isfolder(outDir), mkdir(outDir); end
out = fullfile(outDir, ['p207a_' part '.jsonl']);
if isfile(out), delete(out); end
q = jsondecode(fileread(fullfile(inDir, ['p207a_' part '.json'])));
G = struct();
for g = cellify(q.graphs)
    g = g{1};
    if g.n == 0
        G.(key(g.name)) = zeros(0, 0);
    else
        G.(key(g.name)) = reshape(hex2num(cellstr(g.W)), g.n, g.n);
    end
end
switch part
    case 'env', do_env(out, G, bctDir, gvDir, gvBCT, gvHelp);
    case 'eig', do_eig(out, q, G, gvBCT);
    case 'expv', do_expv(out, q);
    case 'small', do_small(out, q, G);
    case 'flow', do_flow(out, q, G);
    case 'flo', do_flo(out, q, G);
    case 'rout', do_rout(out, q, G);
    case 'big', do_big(out, gvBCT);
    otherwise, error('ref_p207a:part', 'unknown part %s', part);
end
end

function do_env(out, G, bctDir, gvDir, gvBCT, gvHelp)
fns = {'eigenvector_centrality_und', 'subgraph_centrality', 'strengths_und', 'kcore_bu', 'kcore_bd', 'gtom', 'flow_coef_bd', ...
       'distance_wei_floyd', 'retrieve_shortest_path', 'rout_efficiency', 'mean_first_passage_time', 'gtom2', 'kcore_bu2', ...
       'flow_coef_bd_FC', 'flow_coef_bd_total', 'rout_efficiency2', 'rout_efficiency_Erout', 'rout_efficiency_Eloc', ...
       'route_efficiency2', 'route_efficiency_Erout', 'route_efficiency_Eloc', 'mean_first_passage_time2'};
rec = newrec('p207a-env', 'env');
rec.version = version;
for i = 1:numel(fns)
    rec.notes.(['which_bct_' fns{i}]) = clean(which(fns{i}), bctDir, gvDir);
    rec.notes.(['exist_bct_' fns{i}]) = exist(fns{i});
end
addpath(gvBCT);
for i = 1:numel(fns)
    rec.notes.(['which_gv_' fns{i}]) = clean(which(fns{i}), bctDir, gvDir);
end
rmpath(gvBCT);
emit(out, rec);
names = {'route_efficiency2', 'route_efficiency_Erout', 'route_efficiency_Eloc'};
Ws = {G.g_b5k5, G.g_w5};
for a = 1:2
    VPData = {Ws{a}};
    for i = 1:numel(names)
        rec = newrec(sprintf('p207a-env-menu-%s-%d', names{i}, a), 'menu');
        rec.name = names{i};
        try
            r = eval([names{i} '(VPData{1})']); %#ok<NASGU>
            rec.notes.result = 'returned';
        catch err
            rec.error = struct('identifier', err.identifier, 'message', err.message);
        end
        emit(out, rec);
    end
end
end

function do_eig(out, q, G, gvBCT)
for c = cellify(q.cases)
    c = c{1};
    W = G.(key(c.graph));
    n = size(W, 1);
    rec = newrec([c.case '-ev'], 'eigv');
    rec.graph = c.graph; rec.n = n;
    try
        rec.outputs.v = eigenvector_centrality_und(W);
        if n >= 1
            [V, D] = eig(W);
            d = diag(D);
            [~, idx] = max(d);
            rec.outputs.d = d;
            rec.outputs.idx = idx;
            rec.outputs.vcol = V(:, idx);
            if n <= 12, rec.outputs.V = V; end
        end
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
    end
    addpath(gvBCT);
    try
        rec.outputs.v_gv = eigenvector_centrality_und(W);
    catch err
        rec.notes.gv_error = [err.identifier ': ' err.message];
    end
    rmpath(gvBCT);
    emit(out, rec);
    rec = newrec([c.case '-sg'], 'subg');
    rec.graph = c.graph; rec.n = n;
    try
        rec.outputs.v = subgraph_centrality(W);
        [V, L] = eig(W);
        lam = diag(L);
        V2 = V.^2;
        E = exp(lam);
        r = V2 * E;
        rec.outputs.lam = lam;
        rec.outputs.E = E;
        rec.outputs.r = r;
        rec.notes.consistent = isequaln(real(r), rec.outputs.v);
        if n <= 12, rec.outputs.V = V; end
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
    end
    emit(out, rec);
end
for c = cellify(q.asym)
    c = c{1};
    W = G.(key(c.graph));
    rec = newrec([c.case '-ev'], 'asym');
    rec.graph = c.graph; rec.n = size(W, 1);
    try
        rec.outputs.v = eigenvector_centrality_und(W);
        [V, D] = eig(W);
        rec.outputs.V = V;
        rec.outputs.D = diag(D);
        rec.notes.complex = ~isreal(V) || ~isreal(D);
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
    end
    emit(out, rec);
    rec = newrec([c.case '-sg'], 'asym');
    rec.graph = c.graph; rec.n = size(W, 1);
    try
        rec.outputs.v = subgraph_centrality(W);
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
    end
    emit(out, rec);
end
end

function do_expv(out, q)
arrays = cellify(q.arrays);
for k = 1:numel(arrays)
    a = arrays{k};
    x = hex2num(cellstr(a.x));
    x = x(:);
    rec = newrec(['p207a-expv-' a.name], 'expv');
    rec.outputs.x = x;
    rec.outputs.y_col = exp(x);
    rec.outputs.y_row = exp(x.');
    if numel(x) <= 5000
        ys = zeros(size(x));
        for i = 1:numel(x), ys(i) = exp(x(i)); end
        rec.outputs.y_scalar = ys;
    end
    emit(out, rec);
end
x = hex2num(cellstr(arrays{1}.x));
x = x(:);
rec = newrec('p207a-expv-lens', 'expv');
Lv = q.lens;
y = zeros(0, 1);
for L = Lv(:)'
    if L <= numel(x)
        y = [y; exp(x(1:L))]; %#ok<AGROW>
    end
end
rec.outputs.lens = Lv(:);
rec.outputs.y_lens = y;
emit(out, rec);
rec = newrec('p207a-expv-mat', 'expv');
rec.outputs.y_mat = exp(reshape(x(1:36), 6, 6));
rec.outputs.y_mat3 = exp(reshape(x(1:2*3*4), 2, 3, 4));
emit(out, rec);
sqs = cellify(q.sqr);
for k = 1:numel(sqs)
    a = sqs{k};
    x = hex2num(cellstr(a.x));
    x = x(:);
    rec = newrec(['p207a-sqr-' a.name], 'sqr');
    rec.outputs.x = x;
    rec.outputs.pow = x.^2;
    rec.outputs.mul = x .* x;
    ys = zeros(size(x));
    for i = 1:numel(x), ys(i) = x(i)^2; end
    rec.outputs.mpow_scalar = ys;
    M = reshape(x(1:floor(numel(x) / 4) * 4), 4, []);
    rec.outputs.pow_mat = M.^2;
    emit(out, rec);
end
end

function do_small(out, q, G)
for c = cellify(q.strg)
    c = c{1};
    W = G.(key(c.graph));
    rec = newrec(c.case, 'strg');
    rec.graph = c.graph; rec.n = size(W, 1);
    try
        rec.outputs.str = strengths_und(W);
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
    end
    emit(out, rec);
end
for c = cellify(q.kcor)
    c = c{1};
    W = G.(key(c.graph));
    n = size(W, 1);
    rec = newrec(c.case, 'kcor');
    rec.graph = c.graph; rec.n = n; rec.k = c.k; rec.bd = c.bd;
    try
        if c.bd
            [K, kn, po, pl] = kcore_bd(W, c.k);
        else
            [K, kn, po, pl] = kcore_bu(W, c.k);
        end
        if n <= 100
            rec.outputs.K = K;
        else
            rec.outputs.rs = sum(K, 2);
            rec.outputs.cs = sum(K, 1);
        end
        rec.outputs.kn = kn;
        rec.outputs.po = po;
        rec.outputs.pl = pl;
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
    end
    emit(out, rec);
end
for c = cellify(q.gtom)
    c = c{1};
    W = G.(key(c.graph));
    n = size(W, 1);
    rec = newrec(c.case, 'gtom');
    rec.graph = c.graph; rec.n = n; rec.steps = c.steps;
    try
        txt = evalc('gt = gtom(W, c.steps);');
        rec.outputs.gt = gt;
        rec.notes.stdout = txt;
        rec.notes.issparse = issparse(gt);
        if c.steps == 5 && n <= 130
            txt2 = evalc('gt2 = gtom2(W);');
            rec.notes.wrapper_equal = isequaln(gt, gt2);
            rec.notes.wrapper_stdout = txt2;
        end
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
    end
    emit(out, rec);
end
end

function do_flow(out, q, G)
for c = cellify(q.cases)
    c = c{1};
    W = G.(key(c.graph));
    n = size(W, 1);
    rec = newrec(c.case, 'flow');
    rec.graph = c.graph; rec.n = n;
    try
        [fc, FC, tf] = flow_coef_bd(W);
        rec.outputs.fc = fc;
        rec.outputs.FC = FC;
        rec.outputs.total = tf;
        if n <= 130
            a = flow_coef_bd_FC(W);
            txt = evalc('b = flow_coef_bd_total(W);'); %#ok<NASGU>
            rec.notes.wrap_FC_equal = isequaln(a, FC);
            rec.notes.wrap_total_equal = isequaln(b, tf);
        end
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
    end
    emit(out, rec);
end
end

function do_flo(out, q, G)
for c = cellify(q.cases)
    c = c{1};
    W = G.(key(c.graph));
    n = size(W, 1);
    rec = newrec(c.case, 'flo');
    rec.graph = c.graph; rec.n = n; rec.tr = c.tr;
    H = []; P = [];
    try
        if strcmp(c.tr, 'none')
            [S, H, P] = distance_wei_floyd(W);
            S1 = distance_wei_floyd(W);
        else
            [S, H, P] = distance_wei_floyd(W, c.tr);
            S1 = distance_wei_floyd(W, c.tr);
        end
        rec.outputs.S = S;
        rec.outputs.H = H;
        rec.outputs.P = P;
        rec.notes.one_output_equal = isequaln(S, S1);
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
    end
    if isempty(H) && isempty(P) && n > 0 && ~isfield(rec, 'error')
        rec.notes.empty_paths = true;
    end
    if ~isempty(c.pairs) && ~isfield(rec, 'error')
        pr = reshape(c.pairs.', 2, []).';
        for t = 1:size(pr, 1)
            s0 = pr(t, 1); t0 = pr(t, 2);
            fld = sprintf('%d_%d', s0, t0);
            try
                rec.outputs.(['p_' strrep(fld, '-', 'm')]) = retrieve_shortest_path(s0, t0, H, P);
            catch err
                rec.notes.(['e_' strrep(fld, '-', 'm')]) = [err.identifier ': ' err.message];
            end
        end
    end
    emit(out, rec);
end
end

function do_rout(out, q, G)
for c = cellify(q.cases)
    c = c{1};
    W = G.(key(c.graph));
    n = size(W, 1);
    rec = newrec(c.case, 'rout');
    rec.graph = c.graph; rec.n = n; rec.tr = c.tr;
    try
        if strcmp(c.tr, 'none')
            [GE, Er, El] = rout_efficiency(W);
        else
            [GE, Er, El] = rout_efficiency(W, c.tr);
        end
        rec.outputs.GE = GE;
        rec.outputs.Er = Er;
        rec.outputs.El = El;
        if strcmp(c.tr, 'inv') && n <= 30
            t1 = evalc('a = rout_efficiency2(W);'); %#ok<NASGU>
            t2 = evalc('b = rout_efficiency_Erout(W);'); %#ok<NASGU>
            t3 = evalc('e = rout_efficiency_Eloc(W);'); %#ok<NASGU>
            rec.notes.wrap_GE_equal = isequaln(a, GE);
            rec.notes.wrap_Er_equal = isequaln(b, Er);
            rec.notes.wrap_El_equal = isequaln(e, El);
        end
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
    end
    emit(out, rec);
end
end

function do_big(out, gvBCT)
% n = 1000: BCT 2019 eigenvector_centrality_und takes the eigs branch. Inputs are built here from rng.
for kind = 1:2
    rng(7 + kind, 'twister');
    A = rand(1000);
    if kind == 1
        A = double(A > 0.97);
    end
    A = triu(A, 1);
    A = A + A.';
    rec = newrec(sprintf('p207a-big-%d-begin', kind), 'begin');
    emit(out, rec);
    rec = newrec(sprintf('p207a-big-%d', kind), 'big');
    rec.kind = kind;
    try
        rng(1, 'twister');
        rec.outputs.v1 = eigenvector_centrality_und(A);
        rec.outputs.after1 = rand(1, 2);
        rng(2, 'twister');
        rec.outputs.v2 = eigenvector_centrality_und(A);
        rec.outputs.after2 = rand(1, 2);
        rng(1, 'twister');
        rec.outputs.v3 = eigenvector_centrality_und(A);
        rec.outputs.d6 = eigs(sparse(A));
        [V, D] = eig(A);
        d = diag(D);
        [~, idx] = max(d);
        rec.outputs.vdense = abs(V(:, idx));
        rec.outputs.dtop = d(end - 5:end);
        rec.outputs.idx = idx;
        addpath(gvBCT);
        try
            rec.outputs.v_gv = eigenvector_centrality_und(A);
        catch err
            rec.notes.gv_error = [err.identifier ': ' err.message];
        end
        rmpath(gvBCT);
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
    end
    emit(out, rec);
end
end

function s = clean(w, bctDir, gvDir)
s = strrep(strrep(w, bctDir, '<bct>'), gvDir, '<gv>');
end

function k = key(name)
k = ['g_' strrep(strrep(name, '-', '_'), '.', 'p')];
end

function c = cellify(s)
if isempty(s), c = {}; elseif iscell(s), c = s(:)'; else, c = num2cell(s(:)'); end
end

function rec = newrec(caseId, part)
rec = struct('case', caseId, 'part', part, 'outputs', struct(), 'notes', struct());
end

function emit(out, rec)
f = fieldnames(rec.outputs);
o2 = struct();
for i = 1:numel(f)
    v = rec.outputs.(f{i});
    if ischar(v) || isstruct(v), continue, end
    if isnumeric(v) && ~isreal(v)
        o2.([f{i} '_re']) = hexrec(real(v));
        o2.([f{i} '_im']) = hexrec(imag(v));
    else
        o2.(f{i}) = hexrec(v);
    end
end
rec.outputs = o2;
fid = fopen(out, 'a');
fprintf(fid, '%s\n', jsonencode(rec));
fclose(fid);
end

function s = hexrec(v)
v = double(v);
if isempty(v)
    s = struct('size', size(v), 'hex', {{}});
else
    s = struct('size', size(v), 'hex', {cellstr(num2hex(v(:)))'});
end
end
