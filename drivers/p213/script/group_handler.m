function varargout = group_handler(what, varargin)
% Stand-in "script" (P2-13 battery design section 1.1). Written only from that wording and the calling form it describes, not from any toolbox file.
% The search is replaced by a script that prescribes the communities; the merge is computed by GraphVar's own unchanged line.
% It computes nothing: it keeps the columns it is handed (first pass of a level), reports a gain of 0 for every node, and answers the partition
% P213.plan{level}. Where the plan has no more levels it answers 1, 2, ..., m.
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
    case 'move'
        if P213.passes(P213.level) == 1
            P213.is_sparse(P213.level) = double(issparse(varargin{2}));
            if P213.level > 1 || P213.keep_b
                P213.cols{P213.level}{varargin{1}} = varargin{2};
            end
        end
        varargout{1} = 0;
    case 'return'
        m = P213.m(P213.level);
        if P213.level <= numel(P213.plan)
            y = P213.plan{P213.level};
            if numel(y) ~= m
                error('p213:script:plan', 'level %d has %d nodes, its prescribed partition %d', P213.level, m, numel(y));
            end
        else
            y = (1:m)';
        end
        P213.numbering{P213.level} = y;
        varargout{1} = y;
    otherwise
        error('p213:script:call', 'unexpected call %s', what);
end
end
