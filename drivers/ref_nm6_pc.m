function ref_nm6_pc(bctDir, gvDir, inFile, outDir)
% nm6 part pc: participation_coef, module_degree_zscore and diversity_coef_sign on (W, Ci) with Ci given.
% order "bct": BCT 2019 first on the path; "both" also runs with GraphVar's ext/BCT first (record suffix -gv).
[q, out, gvBCT] = nm6_util('open', bctDir, gvDir, inFile, outDir, 'pc');
G = nm6_util('graphs', q);
cache = struct('name', '', 'W', []);
for c = nm6_util('cellify', q.pc)
    c = c{1};
    g = G(c.graph);
    if ~strcmp(cache.name, c.graph)
        cache.name = c.graph;
        cache.W = nm6_util('W', g);
    end
    W = cache.W;
    ci = c.ci(:);
    if strcmp(c.orient, 'row'), ci = ci.'; end
    orders = {'bct'};
    if strcmp(c.order, 'both'), orders = {'bct', 'gv'}; end
    for oi = 1:numel(orders)
        order = orders{oi};
        if strcmp(order, 'gv'), addpath(gvBCT); end
        suffix = '';
        if strcmp(order, 'gv'), suffix = '-gv'; end
        rec = nm6_util('newrec', [c.case suffix], 'pc');
        rec.fn = c.fn; rec.graph = c.graph; rec.order = order; rec.orient = c.orient;
        rec.notes.which = nm6_util('clean', which(c.fn), bctDir, gvDir);
        nm6_util('warn0');
        try
            if strcmp(c.fn, 'diversity_coef_sign')
                [a, b] = diversity_coef_sign(W, ci);
                rec.outputs.Hpos = a; rec.outputs.Hneg = b;
            else
                rec.outputs.out1 = feval(c.fn, W, ci);
            end
        catch err
            rec.error = nm6_util('err', err);
        end
        rec = nm6_util('warn1', rec);
        if strcmp(order, 'gv'), rmpath(gvBCT); end
        nm6_emit(out, rec);
    end
end
end
