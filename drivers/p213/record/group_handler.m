function varargout = group_handler(what, varargin)
% Stand-in "record" (P2-13 battery design section 1.1). Written only from that wording and the calling form it describes, not from any toolbox file.
% It computes nothing: it keeps the columns it is handed (first pass of a level) and the numbering at the end of each level, and passes every
% call on, unchanged, to p213_group_handler, a byte copy of GraphVar's compiled file that the workflow makes on the runner. The answer it gives
% is that file's answer. Gains are not kept.
% A level starts when the numbering handed over is 1, 2, ..., m.
global P213
switch what
    case 'assign'
        y = varargin{1};
        m = numel(y);
        if isequal(y(:), (1:m)')
            P213.level = P213.level + 1;
            P213.m(P213.level) = m;
            P213.passes(P213.level) = 1;
            P213.is_sparse(P213.level) = -1;
            P213.cols{P213.level} = cell(1, m);
        else
            P213.passes(P213.level) = P213.passes(P213.level) + 1;
        end
        p213_group_handler('assign', y);
    case 'move'
        if P213.passes(P213.level) == 1
            P213.is_sparse(P213.level) = double(issparse(varargin{2}));
            if P213.level > 1 || P213.keep_b
                P213.cols{P213.level}{varargin{1}} = varargin{2};
            end
        end
        varargout{1} = p213_group_handler('move', varargin{1}, varargin{2});
    case 'return'
        y = p213_group_handler('return');
        P213.numbering{P213.level} = y;
        varargout{1} = y;
    otherwise
        error('p213:record:call', 'unexpected call %s', what);
end
end
