function varargout = g3_input(cmd, varargin)
% G3 battery driver (P2-10 section 1.3 and section 2.1; P2-11 section 3.1, section 3.3 and section 3.6 item 1). Follows the spec wording only.
% The subjects of a set and the matrix a job hands an item. It computes nothing of GraphVar's: the thresholding is BCT 2019's functions
% called as P2-10 section 2.1 says, the rest is the section's wording. Commands:
%   S = g3_input('subject', kitDir, set, sub)   reads the subject's words: struct R, P (a matrix, or a 1 x nwin cell for a dynamic set)
%   g3_input('mat', file, set, S)               writes the subject's .mat file: the matrix field set.field, PValMatrix where the set has p-values,
%                                               is_dyn = 1 for a dynamic subject (P2-11 section 3.1: one .mat file per subject)
%   A = g3_input('matrix', S, thrText, thrType, mask, list, rule)
%                                               the matrix a job hands an item (window 1 of a dynamic subject): delete the masked regions;
%                                               threshold (type 1 BCT proportional, 2 BCT absolute, 3 keep R where the p-value matrix is not
%                                               above the threshold then the diagonal to 0, 4 R with the diagonal to 0); binary list: every
%                                               nonzero entry becomes 1 (negative ones too); weighted list: rule 1 absolute values, rule 2
%                                               negative entries to 0, rule 0 keeps the matrix
%   c = g3_input('contract', A)                 symmetric, n_edges (nonzero off-diagonal entries, halved when symmetric), n_offdiag_nonzero,
%                                               min_abs_nonzero ([] when none), connected (the support, read as undirected)
% The set file format is the reading of P2-11 section 3.1 ("16-hex binary64 words, subject by subject"): the file named by the subject's
% entry holds 16-hex-digit words separated by white space, column-major, the n x n words of R (window after window for a dynamic subject),
% then, where the set has p-values, the words of PValMatrix in the same layout.
switch cmd
    case 'subject'
        varargout{1} = read_subject(varargin{:});
    case 'mat'
        write_mat(varargin{:});
    case 'matrix'
        varargout{1} = item_matrix(varargin{:});
    case 'contract'
        varargout{1} = contract(varargin{1});
    otherwise
        error('g3:input:cmd', 'g3_input: unknown command %s', cmd);
end
end

function S = read_subject(kit, set, sub)
txt = fileread(fullfile(kit, sub.file));
w = regexp(txt, '[0-9a-fA-F]{16}', 'match');
n = set.n;
nw = max(set.nwin, 1);
blocks = 1 + double(logical(set.pvalues));
if numel(w) ~= n * n * nw * blocks
    error('g3:input:words', 'subject %s: %d words, expected %d', sub.name, numel(w), n * n * nw * blocks);
end
X = hex2num(w(:));
dyn = strcmp(set.kind, 'dynamic');
R = cell(1, nw);
P = cell(1, nw);
for k = 1:nw
    R{k} = reshape(X((k - 1) * n * n + (1:n * n)), n, n);
    if blocks == 2
        P{k} = reshape(X(nw * n * n + (k - 1) * n * n + (1:n * n)), n, n);
    end
end
if ~dyn
    R = R{1};
    P = P{1};
end
S = struct('R', {R}, 'P', {P});
end

function write_mat(file, set, S)
c = struct();
c.(set.field) = S.R;
if set.pvalues
    c.PValMatrix = S.P;
end
if strcmp(set.kind, 'dynamic')
    c.is_dyn = 1;
end
save(file, '-struct', 'c');
end

function A = item_matrix(S, thrText, thrType, mask, list, rule)
R = S.R;
P = S.P;
if iscell(R), R = R{1}; end
if iscell(P), P = P{1}; end
if ~isempty(mask)
    keep = mask(:)' ~= 0;
    R = R(keep, keep);
    if ~isempty(P), P = P(keep, keep); end
end
t = str2double(thrText);
switch thrType
    case 1
        A = threshold_proportional(R, t);
    case 2
        A = threshold_absolute(R, t);
    case 3
        A = R;
        A(P > t) = 0;
        A(1:size(A, 1) + 1:end) = 0;
    case 4
        A = R;
        A(1:size(A, 1) + 1:end) = 0;
    otherwise
        error('g3:input:type', 'threshold type %d is out of G3', thrType);
end
if strcmp(list, 'B')
    A = double(A ~= 0);
elseif rule == 1
    A = abs(A);
elseif rule == 2
    A(A < 0) = 0;
end
end

function c = contract(A)
n = size(A, 1);
sym = isequal(A, A.');
O = A;
O(1:n + 1:end) = 0;
nz = O ~= 0;
cnt = nnz(nz);
c = struct('symmetric', sym, 'n_edges', cnt / (1 + double(sym)), 'n_offdiag_nonzero', cnt, 'min_abs_nonzero', [], 'connected', true);
if cnt > 0
    c.min_abs_nonzero = min(abs(O(nz)));
end
U = nz | nz.';
seen = false(1, n);
if n > 0
    seen(1) = true;
    front = 1;
    while ~isempty(front)
        nxt = find(any(U(front, :), 1) & ~seen);
        seen(nxt) = true;
        front = nxt;
    end
end
c.connected = all(seen);
end
