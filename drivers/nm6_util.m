function varargout = nm6_util(what, varargin)
% Small helpers for the nm6 drivers, one entry point (a single file, so a typo cannot hide in a separate file):
%   rec = nm6_util('newrec', caseId, part)
%   c   = nm6_util('cellify', s)
%   e   = nm6_util('err', err)
%   s   = nm6_util('clean', path, bctDir, gvDir)
%   [q, out, gvBCT] = nm6_util('open', bctDir, gvDir, inFile, outDir, part)
%   G   = nm6_util('graphs', q)       name -> graph struct
%   W   = nm6_util('W', g)
%   nm6_util('warn0')                 reset lastwarn
%   rec = nm6_util('warn1', rec)      attach lastwarn, if any
switch what
    case 'newrec'
        varargout{1} = struct('case', varargin{1}, 'part', varargin{2}, 'outputs', struct(), 'notes', struct());
    case 'cellify'
        s = varargin{1};
        if iscell(s), varargout{1} = s(:)'; else, varargout{1} = num2cell(s(:)'); end
    case 'err'
        err = varargin{1};
        varargout{1} = struct('identifier', err.identifier, 'message', err.message);
    case 'clean'
        varargout{1} = strrep(strrep(varargin{1}, varargin{2}, '<bct>'), varargin{3}, '<gv>');
    case 'open'
        bctDir = varargin{1}; gvDir = varargin{2}; inFile = varargin{3}; outDir = varargin{4}; part = varargin{5};
        q = jsondecode(fileread(inFile));
        if ~isfolder(outDir), mkdir(outDir); end
        out = fullfile(outDir, ['nm6_' part '.jsonl']);
        if isfile(out), delete(out); end
        src = fullfile(gvDir, 'src');
        addpath(fullfile(src, 'gui', 'helper'));
        addpath(bctDir);
        lg = fullfile(getenv('RUNNER_TEMP'), 'logged');
        if isfolder(lg), addpath(lg); end
        varargout{1} = q; varargout{2} = out; varargout{3} = fullfile(src, 'ext', 'BCT');
    case 'graphs'
        G = containers.Map('KeyType', 'char', 'ValueType', 'any');
        for g = nm6_util('cellify', varargin{1}.graphs)
            g = g{1};
            G(g.name) = g;
        end
        varargout{1} = G;
    case 'W'
        g = varargin{1};
        n = g.n;
        if n == 0
            varargout{1} = zeros(0, 0);
        else
            varargout{1} = reshape(hex2num(cellstr(g.W)), n, n);
        end
    case 'warn0'
        lastwarn('');
    case 'warn1'
        rec = varargin{1};
        [m, id] = lastwarn;
        if ~isempty(m) || ~isempty(id)
            rec.notes.warning = struct('identifier', id, 'message', m);
        end
        varargout{1} = rec;
    otherwise
        error('nm6_util:what', 'unknown helper');
end
end
