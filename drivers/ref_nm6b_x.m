function ref_nm6b_x(bctDir, gvDir, inFile, outDir, part)
% nm6b parts lab, len, ag1p and asym: the P2-06 inputs that nm6 did not measure (the eight 'risk' cases run through
% ref_nm6_sg.m with a case selector). Every case records what MATLAB does: the result, or the error, or nothing (a case
% that never returns leaves only its 'begin' record, where one is written).
%   lab   labels that are NaN, Inf or -Inf: agreement, partition_distance (BCT 2019 first, and GraphVar's copy first for
%         vectors), participation_coef / module_degree_zscore / diversity_coef_sign with a NaN in Ci (both path orders).
%   len   a Ci of the wrong length, or with a label that is not a positive integer, for the three participation functions
%         (both path orders).
%   ag1p  agreement of a 1 x p matrix (one node, p columns), p around BCT's block size of 1000 columns. D is p x p, so its
%         words are summarised, not written out: size, an in-session comparison with the grouping-variable reading
%         E(i,j) = (label i == label j and i ~= j), counts, the sign bits of the diagonal and the two 6 x 6 corners.
%   asym  BCT 2019 modularity_und on an asymmetric W after rng(seed): Ci, Q, rand(1, 4).
[q, out, gvBCT] = nm6_util('open', bctDir, gvDir, inFile, outDir, part);
G = nm6_util('graphs', q);
switch part
    case {'lab', 'len'}
        for c = nm6_util('cellify', q.(part))
            c = c{1};
            nm6_emit(out, nm6_util('newrec', [c.case '-begin'], 'begin'));
            switch c.fn
                case 'agreement'
                    one_agreement(out, c, bctDir, gvDir, part);
                case 'partition_distance'
                    one_pd(out, c, bctDir, gvDir, gvBCT, part);
                otherwise
                    one_pc(out, c, G, bctDir, gvDir, gvBCT, part);
            end
        end
    case 'ag1p'
        for c = nm6_util('cellify', q.ag1p)
            c = c{1};
            one_ag1p(out, c, bctDir, gvDir);
        end
    case 'asym'
        for c = nm6_util('cellify', q.asym)
            c = c{1};
            one_asym(out, c, G, bctDir, gvDir);
        end
    otherwise
        error('ref_nm6b_x:part', 'unknown part');
end
end

function v = words(h)
% a list of 16-hex binary64 words as a column; an empty list is a 0 x 1 column
if isempty(h)
    v = zeros(0, 1);
else
    v = hex2num(cellstr(h));
    v = v(:);
end
end

function one_agreement(out, c, bctDir, gvDir, part)
rec = nm6_util('newrec', c.case, part);
rec.fn = c.fn; rec.n = c.n; rec.p = c.p; rec.kind = c.kind;
rec.notes.which = nm6_util('clean', which('agreement'), bctDir, gvDir);
nm6_util('warn0');
try
    L = reshape(words(c.labels), c.n, c.p);
    if strcmp(c.kind, 'cell')
        ci = cell(c.p, 1);
        for j = 1:c.p
            ci{j} = L(:, j);
        end
    else
        ci = L;
    end
    rec = put(rec, 'D', agreement(ci));
catch err
    rec.error = nm6_util('err', err);
end
rec = nm6_util('warn1', rec);
nm6_emit(out, rec);
end

function one_pd(out, c, bctDir, gvDir, gvBCT, part)
orders = {'bct', 'gv'};
for oi = 1:numel(orders)
    order = orders{oi};
    suffix = '';
    if strcmp(order, 'gv'), addpath(gvBCT); suffix = '-gv'; end
    rec = nm6_util('newrec', [c.case suffix], part);
    rec.fn = c.fn; rec.order = order;
    rec.notes.which = nm6_util('clean', which('partition_distance'), bctDir, gvDir);
    nm6_util('warn0');
    try
        X = reshape(words(c.x), c.shape(1), c.shape(2));
        Y = reshape(words(c.y), c.shape(1), c.shape(2));
        [V, M] = partition_distance(X, Y);
        rec = put(rec, 'VIn', V); rec = put(rec, 'MIn', M);
    catch err
        rec.error = nm6_util('err', err);
    end
    rec = nm6_util('warn1', rec);
    if strcmp(order, 'gv'), rmpath(gvBCT); end
    nm6_emit(out, rec);
end
end

function one_pc(out, c, G, bctDir, gvDir, gvBCT, part)
g = G(c.graph);
W = nm6_util('W', g);
ci = words(c.ci);
orders = {'bct', 'gv'};
for oi = 1:numel(orders)
    order = orders{oi};
    suffix = '';
    if strcmp(order, 'gv'), addpath(gvBCT); suffix = '-gv'; end
    rec = nm6_util('newrec', [c.case suffix], part);
    rec.fn = c.fn; rec.graph = c.graph; rec.order = order;
    rec.notes.which = nm6_util('clean', which(c.fn), bctDir, gvDir);
    nm6_util('warn0');
    try
        if strcmp(c.fn, 'diversity_coef_sign')
            [a, b] = diversity_coef_sign(W, ci);
            rec = put(rec, 'Hpos', a); rec = put(rec, 'Hneg', b);
        else
            rec = put(rec, 'out1', feval(c.fn, W, ci));
        end
    catch err
        rec.error = nm6_util('err', err);
    end
    rec = nm6_util('warn1', rec);
    if strcmp(order, 'gv'), rmpath(gvBCT); end
    nm6_emit(out, rec);
end
end

function one_ag1p(out, c, bctDir, gvDir)
nm6_emit(out, nm6_util('newrec', [c.case '-begin'], 'begin'));
rec = nm6_util('newrec', c.case, 'ag1p');
rec.p = c.p;
rec.notes.which = nm6_util('clean', which('agreement'), bctDir, gvDir);
nm6_util('warn0');
try
    L = reshape(double(c.labels(:)), 1, c.p);
    D = agreement(L);
    sz = size(D);
    rec.outputs.size = sz;
    rec.outputs.numel = numel(D);
    rec.outputs.corner = D(1:min(6, sz(1)), 1:min(6, sz(2)));
    rec.outputs.corner_end = D(max(1, sz(1) - 5):sz(1), max(1, sz(2) - 5):sz(2));
    rec.outputs.nnz = nnz(D);
    rec.outputs.sum = sum(D(:));
    rec.outputs.max = max(D(:));
    rec.outputs.min = min(D(:));
    if sz(1) == sz(2)
        rec.outputs.diag_bits_zero = double(all(typecast(diag(D), 'uint64') == 0));
        rec.outputs.symmetric = double(isequal(D, D.'));
    end
    if isequal(sz, [c.p c.p])
        E = double(L(:) == L(:).') .* (1 - eye(c.p));
        rec.outputs.ndiff_vs_grouping_reading = nnz(D ~= E);
    end
catch err
    rec.error = nm6_util('err', err);
end
rec = nm6_util('warn1', rec);
nm6_emit(out, rec);
end

function one_asym(out, c, G, bctDir, gvDir)
g = G(c.graph);
W = nm6_util('W', g);
nm6_emit(out, nm6_util('newrec', [c.case '-begin'], 'begin'));
rec = nm6_util('newrec', c.case, 'asym');
rec.fn = c.fn; rec.graph = c.graph; rec.seed = c.seed;
rec.notes.which = nm6_util('clean', which(c.fn), bctDir, gvDir);
rec.notes.symmetric_input = double(isequal(W, W.'));
nm6_util('warn0');
try
    rng(c.seed, 'twister');
    [Ci, Q] = feval(c.fn, W);
    rec = put(rec, 'Ci', Ci); rec = put(rec, 'Q', Q);
    rec.outputs.after = rand(1, 4);
catch err
    rec.error = nm6_util('err', err);
end
rec = nm6_util('warn1', rec);
nm6_emit(out, rec);
end

function rec = put(rec, name, v)
% Store an output. A complex value (nm6_emit writes real words only) is stored as two fields, name_re and name_im, and
% the class is noted, so no case can stop the driver.
if isnumeric(v) || islogical(v)
    if isreal(v)
        rec.outputs.(name) = v;
    else
        rec.outputs.([name '_re']) = real(v);
        rec.outputs.([name '_im']) = imag(v);
        rec.notes.([name '_complex']) = 1;
    end
else
    rec.notes.([name '_class']) = class(v);
end
end
