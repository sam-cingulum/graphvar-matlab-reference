function ref_nm6_prim(bctDir, gvDir, inFile, outDir)
% nm6 part prim: log of probabilities and counts (vector, one at a time, windows, matrix shape) and
% mean/std/var of vectors (GraphVar's z-score and diversity use them).
[q, out] = nm6_util('open', bctDir, gvDir, inFile, outDir, 'prim');

try
    x = hex2num(cellstr(q.prim.log));
    x = x(:);
    rec = nm6_util('newrec', 'nm6-prim-log', 'prim');
    rec.outputs.x = x;
    rec.outputs.logv = log(x);
    ys = zeros(size(x));
    for i = 1:numel(x)
        ys(i) = log(x(i));
    end
    rec.outputs.logs = ys;
    wins = [1:20, 32, 33, 64, 65, 127, 128, 129, 1000];
    w = [];
    for L = wins
        y = log(x(1:L));
        w = [w; y]; %#ok<AGROW>
    end
    rec.outputs.logwin = w;
    k = floor(numel(x) / 100);
    rec.outputs.logmat = log(reshape(x(1:100 * k), 100, k));
    rec.outputs.logrow = log(x(1:1000).');
    rec.outputs.sqrtv = sqrt(x);
    nm6_emit(out, rec);
catch err
    rec = nm6_util('newrec', 'nm6-prim-log', 'prim');
    rec.error = nm6_util('err', err);
    nm6_emit(out, rec);
end

for c = nm6_util('cellify', q.prim.std)
    c = c{1};
    rec = nm6_util('newrec', c.case, 'prim');
    rec.kind = c.kind; rec.L = c.L; rec.seed = c.seed;
    try
        rng(c.seed, 'twister');
        L = c.L;
        switch c.kind
            case 'rand'
                x = rand(L, 1);
            case 'equal'
                x = 0.1 * ones(L, 1);
            case 'int'
                x = floor(10 * rand(L, 1));
            case 'signed'
                U1 = rand(L, 1); U2 = rand(L, 1);
                x = (U1 - 0.5) .* 2.^(floor(64 * U2) - 32);
            otherwise
                error('nm6:kind', 'unknown kind');
        end
        rec.outputs.x = x;
        rec.outputs.mean = mean(x);
        rec.outputs.std = std(x);
        rec.outputs.var = var(x);
        rec.outputs.z = (x - mean(x)) ./ std(x);
        rec.outputs.after = rand(1, 4);
    catch err
        rec.error = nm6_util('err', err);
    end
    nm6_emit(out, rec);
end
end
