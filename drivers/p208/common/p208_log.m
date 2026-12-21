function out = p208_log(a, d, v1)
% P2-08 battery: harness-owned sink of the logged copy of modularity_und (tools/p208_make_logged.py).
%   p208_log('reset')      clear the table
%   S = p208_log('get')    struct: key (m x 4), n (m x 1), d (sum n x 1), v1 (sum n x 1), calls, conflicts
%   p208_log(Bg, d, v1)    a call made by the copy: the matrix handed to eig, all its eigenvalues, the leading eigenvector.
% A matrix seen before is not stored again (its stored words are compared with the new ones; a difference is counted in conflicts).
persistent T
if isempty(T), T = struct('keys', {{}}, 'd', {{}}, 'v1', {{}}, 'calls', 0, 'conflicts', 0); end
out = [];
if ischar(a)
    if strcmp(a, 'reset')
        T = struct('keys', {{}}, 'd', {{}}, 'v1', {{}}, 'calls', 0, 'conflicts', 0);
    elseif strcmp(a, 'get')
        m = numel(T.keys);
        S = struct('key', zeros(m, 4), 'n', zeros(m, 1), 'd', [], 'v1', [], 'calls', T.calls, 'conflicts', T.conflicts);
        for i = 1:m
            if ~isequal(size(T.keys{i}), [1 4])
                error('p208:log:keyShape', 'p208_log get: stored key %d has size %s, expected 1x4', i, mat2str(size(T.keys{i})));
            end
            S.key(i, :) = T.keys{i};
            S.n(i) = numel(T.d{i});
            S.d = [S.d; T.d{i}];
            S.v1 = [S.v1; T.v1{i}];
        end
        out = S;
    end
    return
end
T.calls = T.calls + 1;
k = p208_dig(a);
d = double(d(:));
v1 = double(v1(:));
for i = 1:numel(T.keys)
    if isequal(T.keys{i}, k)
        if ~isequaln(T.d{i}, d) || ~isequaln(T.v1{i}, v1)
            T.conflicts = T.conflicts + 1;
        end
        return
    end
end
T.keys{end+1} = k;
T.d{end+1} = d;
T.v1{end+1} = v1;
end
