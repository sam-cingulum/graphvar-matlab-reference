function ref_nm6_items(bctDir, gvDir, inFile, outDir, part)
% nm6 parts items (graphs with at most 40 nodes) and itemsbig (268 and 379 nodes): a GraphVar menu helper fn(W) after
% rng(seed). order "gv": GraphVar's ext/BCT first on the path (the older Newman and Louvain copies), "bct": BCT 2019 first.
% fix_hpos_Louvain / fix_hneg_Louvain: modularity_louvain_cOut_und(W, 1) (gamma supplied: DEVIATIONS row 40), then
% diversity_coef_sign on its partition. Records out1, out2 (cOut helpers and the fix items: C), after, and which() notes.
if nargin < 5, part = 'items'; end
[q, out, gvBCT] = nm6_util('open', bctDir, gvDir, inFile, outDir, part);
G = nm6_util('graphs', q);
two = {'modularity_louvain_cOut_und', 'modularity_cOut_und'};
for c = nm6_util('cellify', q.items)
    c = c{1};
    g = G(c.graph);
    isbig = g.n >= 100;
    if strcmp(part, 'items') && isbig, continue, end
    if strcmp(part, 'itemsbig') && ~isbig, continue, end
    W = nm6_util('W', g);
    nm6_emit(out, nm6_util('newrec', [c.case '-begin'], 'begin'));
    rec = nm6_util('newrec', c.case, 'items');
    rec.fn = c.fn; rec.graph = c.graph; rec.seed = c.seed; rec.order = c.order;
    if strcmp(c.order, 'gv'), addpath(gvBCT); else, addpath(gvBCT, '-end'); end
    rec.notes.which_community_louvain = nm6_util('clean', which('community_louvain'), bctDir, gvDir);
    rec.notes.which_modularity_und = nm6_util('clean', which('modularity_und'), bctDir, gvDir);
    rec.notes.which_agreement = nm6_util('clean', which('agreement'), bctDir, gvDir);
    rec.notes.which_diversity = nm6_util('clean', which('diversity_coef_sign'), bctDir, gvDir);
    nm6_util('warn0');
    try
        rng(c.seed, 'twister');
        if any(strcmp(c.fn, two))
            [o1, o2] = feval(c.fn, W);
            rec.outputs.out1 = o1; rec.outputs.out2 = o2;
        elseif strcmp(c.fn, 'fix_hpos_Louvain')
            [C, ~] = modularity_louvain_cOut_und(W, 1);
            [H, ~] = diversity_coef_sign(W, C);
            rec.outputs.out1 = H; rec.outputs.out2 = C;
        elseif strcmp(c.fn, 'fix_hneg_Louvain')
            [C, ~] = modularity_louvain_cOut_und(W, 1);
            [~, H] = diversity_coef_sign(W, C);
            rec.outputs.out1 = H; rec.outputs.out2 = C;
        else
            rec.outputs.out1 = feval(c.fn, W);
        end
        rec.outputs.after = rand(1, 4);
    catch err
        rec.error = nm6_util('err', err);
    end
    rec = nm6_util('warn1', rec);
    rmpath(gvBCT);
    nm6_emit(out, rec);
end
end
