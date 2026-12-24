#!/usr/bin/env ruby
# essentials21_packed_loader.rb — make a PACKED Essentials 21 game run the dex's ports.
#
# Nova's Data/Scripts.rxdata is a stub that loads every .rb under Data/Scripts/, so a
# file dropped in 998_ChrookedMods/ runs. Pokémon Revival ships all its code inside
# Data/Scripts.rxdata: its Data/Scripts/ folder is a leftover the game never reads, and
# a port installed there does nothing. This adds one script entry, just before Main,
# that loads Data/Scripts/998_*/*.rb in name order.
#
# They load right after PluginManager.runPlugins, not at boot: plugins such as the
# Deluxe Battle Kit redefine battle methods whole, which would drop a wrapper installed
# before them. A file that raises is logged to chrooked_load.log and skipped.
#
# Idempotent: an existing entry is replaced, and an unchanged file is not rewritten.
# Usage: ruby scripts/essentials21_packed_loader.rb GAME_DIR
require "zlib"

ENTRY = "ChrookedLoader"
CODE = <<~'RUBY'
  # chrooked dex: load Data/Scripts/998_*/*.rb once the plugins are in.
  module ChrookedLoader
    ROOT = "Data/Scripts"
    def self.log(text)
      File.open("chrooked_load.log", "a") { |f| f.puts("[chrooked:loader] #{text}") }
    rescue StandardError
    end

    def self.run
      return if @done
      @done = true
      return if !File.directory?(ROOT)
      folders = Dir.entries(ROOT).select { |d| d.start_with?("998_") }.sort
      folders.each do |folder|
        files = Dir.entries("#{ROOT}/#{folder}").select { |f| f.end_with?(".rb") }.sort
        failed = 0
        files.each do |file|
          path = "#{ROOT}/#{folder}/#{file}"
          begin
            code = File.open(path, "rb") { |f| f.read }.force_encoding("UTF-8")
            eval(code, TOPLEVEL_BINDING, path)
          rescue Exception => e
            failed += 1
            log("FAILED #{path}: #{e.class}: #{e.message.to_s[0, 300]}")
          end
        end
        log("#{folder}: #{files.length - failed}/#{files.length} loaded")
      end
    end
  end

  module PluginManager
    class << self
      alias chrooked_loader_runPlugins runPlugins
      def runPlugins(*args)
        ret = chrooked_loader_runPlugins(*args)
        ChrookedLoader.run
        ret
      end
    end
  end
RUBY

game = ARGV.fetch(0) { abort "usage: #{$PROGRAM_NAME} GAME_DIR" }
path = File.join(game, "Data", "Scripts.rxdata")
before = File.binread(path)
scripts = Marshal.load(before)
name = ->(entry) { entry[1].dup.force_encoding("UTF-8") }

kept = scripts.reject { |entry| name.(entry) == ENTRY }
main = kept.rindex { |entry| name.(entry) == "Main" } or abort "no Main script in #{path}"
if kept.none? { |entry| Zlib::Inflate.inflate(entry[2]).include?("def self.runPlugins") }
  abort "#{path} defines no PluginManager.runPlugins: not a packed Essentials 21 game"
end
kept.insert(main, [998_998, ENTRY, Zlib::Deflate.deflate(CODE)])
after = Marshal.dump(kept)
if after == before
  puts "  loader already current"
else
  File.binwrite(path, after)
  puts "  loader written (#{kept.length} scripts)"
end
