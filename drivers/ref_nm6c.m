function ref_nm6c(bctDir, gvDir, inFile, outDir, part, sel)
% nm6c parts big and inf (P2-06). Every case is selected by its number, so each one has its own workflow step, its own timeout
% and its own file nm6_<part><K>.jsonl. A 'begin' record is written first; a begin with no result means the call did not return.
%   big  the 1000-run GraphVar consensus helpers at n = 379. After rng(seed): [C, agree] = fn(W) and after = rand(1, 4).
%        fn modularity_cOut_und                    the helper as GraphVar calls it (W only).
%        fn fix_modularity_louvain_cOut_und        modularity_louvain_cOut_und(W, 1): gamma supplied (DEVIATIONS 40).
%        order "bct": BCT 2019 first on the path; "gv": GraphVar's ext/BCT first. Records are laid out like nm6's `items` records
%        (out1 = C, out2 = agree, after), with fn and order, so one scorer reads both.
%   inf  an Inf label in Ci: participation_coef, module_degree_zscore or diversity_coef_sign on (W, Ci), BCT 2019 first.
if nargin < 6 || isempty(sel)
    error('ref_nm6c:sel', 'a case number is required');
end
file = sprintf('%s%d', part, sel);
[q, out, gvBCT] = nm6_util('open', bctDir, gvDir, inFile, outDir, file);
G = nm6_util('graphs', q);
cases = nm6_util('cellify', q.(part));
c = cases{sel};
g = G(c.graph);
W = nm6_util('W', g);
nm6_emit(out, nm6_util('newrec', [c.case '-begin'], 'begin'));
switch part
    case 'big'
        rec = nm6_util('newrec', c.case, 'big');
        rec.fn = c.fn; rec.graph = c.graph; rec.seed = c.seed; rec.order = c.order;
        if strcmp(c.order, 'gv'), addpath(gvBCT); else, addpath(gvBCT, '-end'); end
        rec.notes.which_community_louvain = nm6_util('clean', which('community_louvain'), bctDir, gvDir);
        rec.notes.which_modularity_und = nm6_util('clean', which('modularity_und'), bctDir, gvDir);
        rec.notes.which_agreement = nm6_util('clean', which('agreement'), bctDir, gvDir);
        rec.notes.which_consensus = nm6_util('clean', which('consensus_und'), bctDir, gvDir);
        nm6_util('warn0');
        try
            rng(c.seed, 'twister');
            if strcmp(c.fn, 'modularity_cOut_und')
                [C, agree] = modularity_cOut_und(W);
            elseif strcmp(c.fn, 'fix_modularity_louvain_cOut_und')
                [C, agree] = modularity_louvain_cOut_und(W, 1);
            else
                error('ref_nm6c:fn', 'unknown fn');
            end
            rec.outputs.out1 = C; rec.outputs.out2 = agree;
            rec.outputs.after = rand(1, 4);
        catch err
            rec.error = nm6_util('err', err);
        end
        rec = nm6_util('warn1', rec);
        rmpath(gvBCT);
        nm6_emit(out, rec);
    case 'inf'
        ci = hex2num(cellstr(c.ci));
        ci = ci(:);
        rec = nm6_util('newrec', c.case, 'inf');
        rec.fn = c.fn; rec.graph = c.graph; rec.order = 'bct';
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
        nm6_emit(out, rec);
    otherwise
        error('ref_nm6c:part', 'unknown part');
end
end
