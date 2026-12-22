function g4_refuse(check, c)
% G4 battery (P2-12 section 5): the refusals. Raises the ruled id and text when the input c breaks the rule, and returns without a word when
% it does not. The caller then runs the item itself: that is the neighbour, which must be accepted.
% Written only from P2-12 sections 5 and 6 (rulings 130, 132, 134, 149 and 157) and the sections named at each rule, not from any toolbox file.
% Entries are 1-based. The first offending one in column-major order is named. The rules of one check run in the order written here.
%   check                fields of c
%   construct            R, id, type; P ([] when it is missing); keep (one flag per region)          R1 R2 R3 R5 R4
%   paths                W, label                                                                    R11 R12 R13 (M76, M77)
%   route                W, label                                                                    R16
%   nonneg               W, label                                                                    R21
%   spectral             W, label, measure                                                           R14 R15 (M78, M79, M80)
%   symmetric            W, fn                                                                       R17 R18
%   partition            Ci, n, fn                                                                   R19b R19a
%   agreement            ci (matrix, or a cell of columns)                                           R19c R19d
%   partition_distance   cx, cy                                                                      R19e
%   noswap               W, directed, iter, network, fn                                              R20
%   zeromean             M, label, network                                                           R22
%   swp                  W, label, network, weighted                                                 R23, then R21 when weighted
%   newman               W, label, fn, directed                                                      R17 unless directed, then R24
%   sums                 W, label                                                                    R25
%   binary               W, label                                                                    R26 R27
switch check
    case 'construct'
        construct(c);
    case 'paths'
        nonneg(c.W, c.label);
        overflow(c.W, c.label);
        if ~any(c.W(:) == 0 & 1 ./ c.W(:) < 0)          % P2-03 section 7.1: with a -0 in W the symmetry is not checked
            mirror(c.W, c.label, '; path transitivity is defined for undirected graphs');
        end
    case 'route'
        nonneg(c.W, c.label);
        overflow(c.W, c.label);
    case 'nonneg'
        nonneg(c.W, c.label);
    case 'spectral'
        % the order of these two is not stated (P2-12 section 5); no registered case breaks both
        if size(c.W, 1) > 1000
            stop('GV:measure:tooLarge', ['%s is not available for more than 1000 regions ' ...
                '(the exact eigendecomposition is specified up to n = 1000)'], c.label);
        end
        mirror(c.W, c.label, ['; ' c.measure ' is defined for undirected graphs']);
    case 'symmetric'
        mirror(c.W, c.fn, '');
    case 'partition'
        partition(c.Ci, c.n, c.fn);
    case 'agreement'
        agree(c.ci);
    case 'partition_distance'
        a = size(c.cx, 1);
        b = size(c.cy, 1);
        if a == 0 || b == 0
            stop('GV:measure:badPartition', 'partition_distance needs at least one node (the partitions have %d and %d rows)', a, b);
        end
    case 'noswap'
        noswap(c);
    case 'zeromean'
        k = find(c.M == 0, 1);
        if ~isempty(k)
            [i, j] = ind2sub(size(c.M), k);
            stop('GV:random:zeroMean', ['%s of %s: the mean over the random networks is 0 at entry (%d,%d), ' ...
                'so the result cannot be normalised'], c.label, c.network, i, j);
        end
    case 'swp'
        if ~(sum(sum(c.W)) > 0)
            stop('GV:measure:swpNoWeight', ['%s of %s: the sum of all entries is not above 0, ' ...
                'so small-world propensity cannot be computed'], c.label, c.network);
        end
        if c.weighted
            nonneg(c.W, c.label);
        end
    case 'newman'
        if ~c.directed
            mirror(c.W, c.fn, '');
        end
        if size(c.W, 1) > 1000 && any(c.W(:) ~= 0)      % without an edge any size is accepted
            stop('GV:measure:tooLarge', ['%s is not available for more than 1000 regions ' ...
                '(the exact eigendecomposition is specified up to n = 1000)'], c.label);
        end
    case 'sums'
        n = size(c.W, 1);
        if (n > 1200 && n < 2048) || n > 4096
            stop('CPM:engine:uncoveredReduction', ['%s is not available for 1201 to 2047 regions or for more than 4096 regions ' ...
                '(this network has %d): the order in which MATLAB adds the numbers is not measured at these sizes, ' ...
                'so the last digits could differ'], c.label, n);
        end
    case 'binary'
        k = find(c.W ~= 0 & c.W ~= 1, 1);               % a NaN is found too; a -0 is not
        if ~isempty(k)
            [i, j] = ind2sub(size(c.W), k);
            stop('GV:measure:notBinary', '%s needs a binary matrix: every entry must be 0 or 1 (entry (%d,%d) is %s)', ...
                c.label, i, j, plain(c.W(k)));
        end
        k = find(diag(c.W) == 1, 1);
        if ~isempty(k)
            stop('GV:measure:selfLoop', '%s needs a matrix without self-connections (entry (%d,%d) is 1)', c.label, k, k);
        end
    otherwise
        error('g4:refuse:check', 'g4_refuse: no rule named %s', check);
end
end

function stop(id, fmt, varargin)
% the message goes through '%s', so nothing in a label or a text is read as a format
error(id, '%s', sprintf(fmt, varargin{:}));
end

function construct(c)
% P1-01 section 2, in its order
[r, n0] = size(c.R);
if r ~= n0
    stop('GV:construct:notSquare', 'Matrix is not square');
end
k = find(~isfinite(c.R), 1);
if ~isempty(k)
    [i, j] = ind2sub([n0, n0], k);
    stop('GV:construct:nonFinite', 'Connectivity matrix contains NaN or Inf (subject %s, entry (%d,%d))', c.id, i, j);
end
if strcmp(c.type, 'significance')
    if ~isequal(size(c.P), [n0, n0]) || ~all(isfinite(c.P(:)))
        stop('GV:construct:pvalues', 'P-value matrix missing, wrong size or not finite (subject %s)', c.id);
    end
end
if numel(c.keep) ~= n0
    stop('GV:construct:regions', 'Region selection has %d entries but the matrix has %d regions (subject %s)', numel(c.keep), n0, c.id);
end
if nnz(c.keep) < 2
    stop('GV:construct:regions', 'Select at least two regions');
end
end

function nonneg(W, label)
% P1-03 section 1.1, check 1 (a -0 is not negative)
k = find(W < 0, 1);
if ~isempty(k)
    [i, j] = ind2sub(size(W), k);
    stop('GV:measure:negativeWeights', ['%s needs non-negative weights (entry (%d,%d) is negative); ' ...
        'choose the absolute or zero negative-weight rule'], label, i, j);
end
end

function overflow(W, label)
% P1-03 section 1.1, check 2: a nonzero weight whose reciprocal is +Inf
k = find(W ~= 0 & 1 ./ W == Inf, 1);
if ~isempty(k)
    [i, j] = ind2sub(size(W), k);
    stop('GV:measure:lengthOverflow', '%s: the weight at entry (%d,%d) is too small to convert to a length', label, i, j);
end
end

function mirror(W, name, tail)
% P2-03 section 0 check 3, P2-07 section 1.1, P2-06 section 8.3: values are compared, so +0 equals -0
k = find(W ~= W.', 1);
if ~isempty(k)
    [i, j] = ind2sub(size(W), k);
    stop('GV:measure:asymmetric', '%s needs a symmetric matrix (entry (%d,%d) differs from entry (%d,%d))%s', name, i, j, j, i, tail);
end
end

function yes = isLabel(x)
% a positive integer; a -0, NaN and Inf are none
yes = isfinite(x) & x > 0 & x == floor(x);
end

function partition(Ci, n, fn)
% P2-06 section 6: the length first, then the labels
if numel(Ci) ~= n
    stop('GV:measure:badPartition', '%s needs one label per node (the partition has %d labels, the matrix has %d nodes)', fn, numel(Ci), n);
end
k = find(~isLabel(Ci(:)), 1);
if ~isempty(k)
    stop('GV:measure:badPartition', '%s needs positive integer labels (entry %d is %s)', fn, k, plain(Ci(k)));
end
end

function agree(ci)
% P2-06 section 7.1: the first bad column is named, whatever its fault.
% Cell: only NaN labels; or a -Inf or a finite label that is no positive integer. A NaN beside other labels and +Inf are allowed.
% Matrix: a column of only NaN labels; for one node (1 x p) any NaN label. Other bad labels are MATLAB's own errors.
asCell = iscell(ci);
if asCell
    p = numel(ci);
else
    p = size(ci, 2);
end
for k = 1:p
    if asCell
        v = ci{k}(:);
    else
        v = ci(:, k);
    end
    if isempty(v)
        continue
    end
    if ~asCell && size(ci, 1) == 1
        if isnan(v)
            stop('GV:measure:badPartition', 'agreement needs positive integer labels (partition %d, entry %d is %s)', k, 1, plain(v));
        end
    elseif all(isnan(v))
        stop('GV:measure:badPartition', 'agreement needs positive integer labels (partition %d has only NaN labels)', k);
    elseif asCell
        e = find(~isLabel(v) & ~isnan(v) & v ~= Inf, 1);
        if ~isempty(e)
            stop('GV:measure:badPartition', 'agreement needs positive integer labels (partition %d, entry %d is %s)', k, e, plain(v(e)));
        end
    end
end
end

function noswap(c)
% P2-05 section 6.1: no two edges of the list with four different end nodes, although at least one swap round is due. An undirected network
% is listed by its lower triangle, a directed one by all its entries.
W = full(c.W);
if ~c.directed
    W = tril(W);
end
[i, j] = find(W);
if floor(numel(i) * c.iter) < 1
    return
end
for e = 1:numel(i)
    if any(i ~= i(e) & i ~= j(e) & j ~= i(e) & j ~= j(e))
        return
    end
end
stop('GV:random:noSwap', ['Random networks: %s has no two edges with four different end nodes, ' ...
    'so %s can never swap an edge.'], c.network, c.fn);
end

function s = plain(v)
% P2-12 section 6: NaN, Inf, -Inf, or the shortest decimal without an exponent that reads back to the same number; -0 is written -0
if isnan(v)
    s = 'NaN';
    return
end
sign = '';
if v < 0 || (v == 0 && 1 / v < 0)
    sign = '-';
end
if isinf(v)
    s = [sign 'Inf'];
    return
end
if v == 0
    s = [sign '0'];
    return
end
for p = 1:17
    t = sprintf('%.*e', p - 1, abs(v));
    if str2double(t) == abs(v)
        break
    end
end
cut = find(t == 'e');
digits = t(1:cut - 1);
digits = digits(digits ~= '.');
ten = str2double(t(cut + 1:end));
if ten < 0
    s = ['0.' repmat('0', 1, -ten - 1) digits];
elseif ten >= numel(digits) - 1
    s = [digits repmat('0', 1, ten - numel(digits) + 1)];
else
    s = [digits(1:ten + 1) '.' digits(ten + 2:end)];
end
s = [sign s];
end
