require "json"
class StubBase
  def self._load(str); new.tap { |o| o.instance_variable_set(:@_raw, str) }; end
end
def stub_const(path)
  parent = Object
  path.split("::").each do |name|
    parent = parent.const_defined?(name, false) ? parent.const_get(name, false) : parent.const_set(name, Class.new(StubBase))
  end
end
def mload(file)
  data = File.binread(file)
  begin
    Marshal.load(data)
  rescue ArgumentError, TypeError => e
    raise unless e.message =~ /undefined class\/module (\S+)/
    stub_const(Regexp.last_match(1)); retry
  end
end
iv = ->(o, n) { o.instance_variable_get("@#{n}") }
dir = ARGV[0]
infos = mload(File.join(dir, "MapInfos.rxdata"))
out = { "maps" => {}, "scripts" => [] }
infos.each { |id, i| out["maps"][id] = { "name" => iv.(i, :name).to_s.dup.force_encoding("UTF-8"), "parent" => iv.(i, :parent_id), "order" => iv.(i, :order) } }
Dir[File.join(dir, "Map[0-9][0-9][0-9].rxdata")].sort.each do |f|
  mid = File.basename(f)[/\d+/].to_i
  m = mload(f)
  (iv.(m, :events) || {}).each do |eid, ev|
    (iv.(ev, :pages) || []).each_with_index do |pg, pi|
      buf = nil
      (iv.(pg, :list) || []).each do |c|
        code = iv.(c, :code); params = iv.(c, :parameters)
        if code == 355 || code == 111 && params[0] == 12
          out["scripts"] << { "map" => mid, "ev" => eid, "page" => pi, "x" => iv.(ev, :x), "y" => iv.(ev, :y), "evname" => iv.(ev, :name).to_s.dup.force_encoding("UTF-8"), "code" => code, "s" => (code == 355 ? params[0] : params[1]).to_s.dup.force_encoding("UTF-8") }
        elsif code == 655 && out["scripts"].last
          out["scripts"].last["s"] += "\n" + params[0].to_s.dup.force_encoding("UTF-8")
        end
      end
    end
  end
end
File.write(ARGV[1], JSON.generate(out))
puts out["maps"].size, out["scripts"].size
