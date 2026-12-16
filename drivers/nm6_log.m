function out = nm6_log(what, val)
% Harness-owned log sink for the logged copies that tools/nm6_make_logged.py writes at run time.
%   nm6_log('reset')        clear the log
%   s = nm6_log('get')      struct, one field per name; every call nm6_log(name, val) appends val(:) to that field (a column)
persistent S
if isempty(S), S = struct(); end
switch what
    case 'reset'
        S = struct();
    case 'get'
        out = S;
    otherwise
        v = double(val(:));
        if isfield(S, what)
            S.(what) = [S.(what); v];
        else
            S.(what) = v;
        end
end
end
