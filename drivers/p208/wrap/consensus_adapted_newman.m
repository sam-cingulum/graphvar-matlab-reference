function varargout = consensus_adapted_newman(varargin)
% P2-08 battery: same-name seeding wrapper (kind 'nodraw'): sets or logs the stream, then calls the original through its captured handle
global P208O
[varargout{1:max(nargout, 1)}] = p208_call('consensus_adapted_newman', 'nodraw', P208O.consensus_adapted_newman, nargout, varargin{:});
end
