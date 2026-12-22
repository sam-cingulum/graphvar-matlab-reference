function out = g4e_clust_wei(W, item)
% G4 battery, arm E body E8 (P2-12 section 4): weighted clustering and transitivity, UND (M65, M67, M69, M71, M73) and the two DIR items with
% normalised weights (M68, M72).
% Written only from P2-01 sections 0 and 1 and DEVIATIONS rows 23 and 24, not from any toolbox file. The cube root and the matrix power are
% MATLAB's own. For M68 and M72 only the rule for a largest weight of 0 is ours; the value is clustering_coef_wd of BCT 2019, called by name.
W = full(W);
n = size(W, 1);
if any(strcmp(item, {'M67', 'M68', 'M71', 'M72'}))
    m = max(abs(W(:)));
    if m ~= 0
        W = W ./ m;
    end
end
switch item
    case {'M65', 'M67'}
        out = sum(nodal(W)) / n;
    case {'M69', 'M71'}
        out = nodal(W);
    case 'M72'
        out = clustering_coef_wd(W);
    case 'M68'
        out = sum(clustering_coef_wd(W)) / n;
    case 'M73'
        [~, cyc, pairs] = nodal(W);
        den = sum(pairs);
        if den == 0
            out = NaN;
        else
            out = sum(cyc) / den;
        end
    otherwise
        error('g4:clust:item', 'g4e_clust_wei: no rule for %s', item);
end
end

function [v, cyc, pairs] = nodal(W)
% M69: the diagonal of C^3 over K (K - 1), with C the cube roots and K the number of nonzero entries of the row; +0 when the diagonal entry is
% 0 or K < 2. n x 1.
K = sum(W ~= 0, 2);
C = W .^ (1 / 3);
cyc = diag(C ^ 3);
pairs = K .* (K - 1);
v = zeros(size(W, 1), 1);
use = cyc ~= 0 & K >= 2;
v(use) = cyc(use) ./ pairs(use);
end
